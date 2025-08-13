from flask import Flask, render_template, jsonify, request
from agent import InterviewState, decide_next_question, record_answer
from fhir import new_encounter, questionnaire_skeleton, append_answer, finalize_encounter
from oura_integration import get_oura_snapshot
import os
import re
import json

app = Flask(__name__)

# Configuration
ALLOW_PHI = os.getenv("ALLOW_PHI", "false").lower() == "true"

# In-memory stores
SESSIONS = {}        # encounter_id -> InterviewState
FHIR_ENCOUNTERS = {} # encounter_id -> Encounter JSON
FHIR_QR = {}         # encounter_id -> QuestionnaireResponse JSON
OURA_TOKENS = {}     # patient_id -> token (MVP; replace with DB later)

def _resolve_oura_token(patient_id: str | None) -> str | None:
    """Resolve Oura token for patient or use global token."""
    if patient_id and patient_id in OURA_TOKENS:
        return OURA_TOKENS[patient_id]
    return os.getenv("OURA_PERSONAL_TOKEN")

def _redact_phi(text: str) -> str:
    """Naively redact PHI tokens."""
    if ALLOW_PHI:
        return text
    
    # Simple redaction patterns
    patterns = [
        r'\b[A-Za-z]+\s+[A-Za-z]+\s+[A-Za-z]+\b',  # Names (3+ words)
        r'\b\d{3}-\d{3}-\d{4}\b',  # Phone numbers
        r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',  # Email
        r'\b\d{3}-\d{2}-\d{4}\b',  # SSN
        r'\b\d+\s+[A-Za-z\s]+(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln|Boulevard|Blvd)\b',  # Address
    ]
    
    redacted_text = text
    for pattern in patterns:
        redacted_text = re.sub(pattern, '[REDACTED]', redacted_text)
    
    return redacted_text

def _process_voice_command(command: str, encounter_id: str) -> dict:
    """Process voice commands and return appropriate response."""
    command_lower = command.lower().strip()
    
    if encounter_id not in SESSIONS:
        return {"error": "Invalid encounter_id"}
    
    state = SESSIONS[encounter_id]
    
    # Voice commands
    if any(word in command_lower for word in ["stop", "quit", "end", "cancel"]):
        return {
            "action": "stop_interview",
            "message": "Interview stopped. Thank you for using AI Nurse."
        }
    
    elif any(word in command_lower for word in ["repeat", "again", "say again"]):
        turn = decide_next_question(state)
        return {
            "action": "repeat_question",
            "question": turn.question,
            "message": f"Repeating: {turn.question}"
        }
    
    elif any(word in command_lower for word in ["help", "assistance", "what can I do"]):
        return {
            "action": "help",
            "message": "You can speak your answers, say 'repeat' to hear the question again, say 'stop' to end the interview, or say 'help' for assistance."
        }
    
    elif any(word in command_lower for word in ["summary", "summary please", "what's my summary"]):
        # Get current summary
        encounter = FHIR_ENCOUNTERS[encounter_id]
        encounter = finalize_encounter(encounter)
        FHIR_ENCOUNTERS[encounter_id] = encounter
        
        soap = {
            "subjective": {
                "chief_complaint": state.chief_complaint,
                "history": state.answers
            },
            "objective": {
                "oura": state.oura_snapshot
            },
            "assessment": {
                "problems": state.symptoms,
                "red_flags": state.red_flags
            },
            "plan": {
                "disposition": "urgent" if state.red_flags else "non-urgent",
                "next_steps": "Seek urgent care" if state.red_flags else "Self-care and schedule follow-up"
            }
        }
        
        disposition = "urgent" if state.red_flags else "non-urgent"
        return {
            "action": "summary",
            "message": f"Based on your symptoms, this appears to be a {disposition} situation. {soap['plan']['next_steps']}",
            "soap": soap
        }
    
    elif any(word in command_lower for word in ["yes", "no", "maybe", "not sure"]):
        # Treat as a simple answer
        return {
            "action": "answer",
            "answer": command,
            "message": f"Recorded answer: {command}"
        }
    
    else:
        # Treat as a regular answer
        return {
            "action": "answer",
            "answer": command,
            "message": f"Recorded answer: {command}"
        }

@app.route('/')
def dashboard():
    return render_template('integrated_dashboard.html')

@app.route('/api/agent/voice/command', methods=['POST'])
def process_voice_command():
    """Process voice commands and return appropriate response."""
    data = request.get_json()
    encounter_id = data.get('encounter_id')
    command = data.get('command', '')
    
    if not encounter_id or not command:
        return jsonify({"error": "Missing encounter_id or command"}), 400
    
    result = _process_voice_command(command, encounter_id)
    return jsonify(result)

@app.route('/api/agent/oura/link', methods=['POST'])
def link_oura():
    """Link Oura token to patient."""
    data = request.get_json()
    patient_id = data.get('patient_id')
    token = data.get('token')
    
    if not patient_id or not token:
        return jsonify({"error": "Missing patient_id or token"}), 400
    
    OURA_TOKENS[patient_id] = token
    return jsonify({"ok": True, "patient_id": patient_id})

@app.route('/api/agent/session', methods=['POST'])
def create_session():
    """Create a new interview session."""
    data = request.get_json()
    patient_id = data.get('patient_id')
    chief_complaint = data.get('chief_complaint', '')
    
    # Create FHIR resources
    encounter = new_encounter(patient_id)
    encounter_id = encounter['id']
    
    qr = questionnaire_skeleton(encounter_id, patient_id)
    qr_id = qr['id']
    
    # Store FHIR resources
    FHIR_ENCOUNTERS[encounter_id] = encounter
    FHIR_QR[encounter_id] = qr
    
    # Initialize interview state
    state = InterviewState(
        encounter_id=encounter_id,
        patient_id=patient_id,
        chief_complaint=chief_complaint
    )
    
    # Try to get Oura snapshot if token available
    token = _resolve_oura_token(patient_id)
    if token:
        oura_data = get_oura_snapshot(patient_id, token=token, window_hours=72)
        if oura_data:
            state.oura_snapshot = oura_data
            state.last_oura_pull = state.started_at
    
    SESSIONS[encounter_id] = state
    
    return jsonify({
        "encounter_id": encounter_id,
        "questionnaire_response_id": qr_id
    })

@app.route('/api/agent/next', methods=['POST'])
def get_next_question():
    """Get the next question in the interview."""
    data = request.get_json()
    encounter_id = data.get('encounter_id')
    
    if not encounter_id or encounter_id not in SESSIONS:
        return jsonify({"error": "Invalid encounter_id"}), 404
    
    state = SESSIONS[encounter_id]
    
    # Try to pull Oura data if not available
    if not state.oura_snapshot:
        token = _resolve_oura_token(state.patient_id)
        if token:
            oura_data = get_oura_snapshot(state.patient_id, token=token, window_hours=72)
            if oura_data:
                state.oura_snapshot = oura_data
                state.last_oura_pull = state.started_at
    
    # Get next question
    turn = decide_next_question(state)
    
    return jsonify({
        "question": turn.question,
        "rationale": turn.rationale,
        "safety": turn.safety,
        "is_complete": turn.is_complete
    })

@app.route('/api/agent/answer', methods=['POST'])
def record_answer_endpoint():
    """Record an answer to a question."""
    data = request.get_json()
    encounter_id = data.get('encounter_id')
    key = data.get('key')
    text = data.get('text')
    answer = data.get('answer')
    
    if not all([encounter_id, key, text, answer]):
        return jsonify({"error": "Missing required fields"}), 400
    
    if encounter_id not in SESSIONS:
        return jsonify({"error": "Invalid encounter_id"}), 404
    
    # Redact PHI if needed
    redacted_answer = _redact_phi(answer)
    
    # Update state
    state = SESSIONS[encounter_id]
    state = record_answer(state, key, redacted_answer)
    SESSIONS[encounter_id] = state
    
    # Update FHIR QuestionnaireResponse
    qr = FHIR_QR[encounter_id]
    qr = append_answer(qr, key, text, redacted_answer)
    FHIR_QR[encounter_id] = qr
    
    return jsonify({"ok": True})

@app.route('/api/agent/summary')
def get_summary():
    """Get interview summary and finalize encounter."""
    encounter_id = request.args.get('encounter_id')
    
    if not encounter_id or encounter_id not in SESSIONS:
        return jsonify({"error": "Invalid encounter_id"}), 404
    
    state = SESSIONS[encounter_id]
    
    # Finalize encounter
    encounter = FHIR_ENCOUNTERS[encounter_id]
    encounter = finalize_encounter(encounter)
    FHIR_ENCOUNTERS[encounter_id] = encounter
    
    # Generate comprehensive assessment
    from agent import _generate_comprehensive_assessment
    comprehensive_assessment = _generate_comprehensive_assessment(state)
    
    # Generate detailed plan based on assessment
    if state.red_flags:
        detailed_plan = "Given the concerning symptoms identified, immediate medical evaluation is recommended. Please seek emergency care or contact your healthcare provider right away. Do not delay seeking medical attention for these symptoms."
    elif any("severe" in symptom.lower() for symptom in state.symptoms):
        detailed_plan = "Your symptoms are moderate to severe and should be evaluated by a healthcare provider within 24-48 hours. Consider scheduling an appointment with your primary care physician or visiting an urgent care facility."
    else:
        detailed_plan = "Your symptoms appear to be mild and manageable with self-care measures. Monitor your symptoms and contact your healthcare provider if they worsen, persist for more than a few days, or if you develop new concerning symptoms."
    
    # Build SOAP note
    soap = {
        "subjective": {
            "chief_complaint": state.chief_complaint,
            "history": state.answers
        },
        "objective": {
            "oura": state.oura_snapshot
        },
        "assessment": {
            "comprehensive_assessment": comprehensive_assessment,
            "problems": state.symptoms,
            "red_flags": state.red_flags
        },
        "plan": {
            "disposition": "urgent" if state.red_flags else "non-urgent",
            "detailed_plan": detailed_plan,
            "next_steps": "Seek urgent care" if state.red_flags else "Self-care and schedule follow-up"
        }
    }
    
    return jsonify({
        "encounter": encounter,
        "questionnaire_response": FHIR_QR[encounter_id],
        "soap": soap
    })

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001) 