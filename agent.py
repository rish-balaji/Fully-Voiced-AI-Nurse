from datetime import datetime, timedelta
from typing import List, Dict, Optional, Union
from pydantic import BaseModel
import re

# Import guard for Oura integration
try:
    from oura_integration import get_oura_snapshot
    OURA_AVAILABLE = True
except ImportError:
    OURA_AVAILABLE = False
    def get_oura_snapshot(patient_id: str, window_hours: int = 72) -> Optional[Dict]:
        return None

class InterviewState(BaseModel):
    encounter_id: str
    patient_id: Optional[str] = None
    chief_complaint: str
    asked: List[str] = []
    answers: List[Dict] = []
    symptoms: List[str] = []
    details: Dict[str, str] = {}
    red_flags: List[str] = []
    oura_snapshot: Optional[Dict] = None
    last_oura_pull: Optional[datetime] = None
    started_at: datetime = datetime.utcnow()

class NextTurn(BaseModel):
    question: str
    rationale: str
    safety: List[str] = []
    is_complete: bool = False

# Oura relevance keywords
OURA_KEYWORDS = {
    "fatigue", "sleep", "insomnia", "exhausted", "headache", 
    "lightheaded", "tachycardia", "shortness of breath", "recovery"
}

def _detect_oura_relevance(text: str) -> bool:
    """Check if text contains Oura-relevant keywords."""
    text_lower = text.lower()
    return any(keyword in text_lower for keyword in OURA_KEYWORDS)

def maybe_pull_oura(state: InterviewState, hours: int = 72) -> InterviewState:
    """Pull Oura data if relevant and not recently pulled."""
    if not OURA_AVAILABLE or not state.patient_id:
        return state
    
    # Check if we should pull Oura data
    should_pull = False
    
    # Check if it's been more than 2 hours since last pull
    if state.last_oura_pull is None:
        should_pull = True
    elif datetime.utcnow() - state.last_oura_pull > timedelta(hours=2):
        should_pull = True
    
    # Check if relevant keywords are detected
    if should_pull:
        relevant_text = f"{state.chief_complaint} {' '.join(str(ans.get('answer', '')) for ans in state.answers)}"
        if _detect_oura_relevance(relevant_text):
            oura_data = get_oura_snapshot(state.patient_id, hours)
            if oura_data:
                state.oura_snapshot = oura_data
                state.last_oura_pull = datetime.utcnow()
    
    return state

def _check_red_flags(state: InterviewState) -> List[str]:
    """Check for red flag combinations."""
    red_flags = []
    
    # Get all answers as text for analysis
    all_text = f"{state.chief_complaint} {' '.join(str(ans.get('answer', '')) for ans in state.answers)}".lower()
    
    # Red flag rule 1: Chest pain + (SOB or sweating or nausea) → urgent
    if "chest pain" in all_text or "chest discomfort" in all_text:
        if any(symptom in all_text for symptom in ["shortness of breath", "sob", "sweating", "nausea"]):
            red_flags.append("Chest pain with associated symptoms - urgent evaluation needed")
    
    # Red flag rule 2: One-sided weakness/facial droop/slurred speech + sudden onset → urgent
    neuro_symptoms = ["weakness", "facial droop", "slurred speech", "numbness", "tingling"]
    if any(symptom in all_text for symptom in neuro_symptoms):
        if "sudden" in all_text or "suddenly" in all_text:
            red_flags.append("Sudden neurological symptoms - urgent evaluation needed")
    
    return red_flags

def decide_next_question(state: InterviewState) -> NextTurn:
    """Decide the next question based on current state."""
    
    # Always start with red flags screen
    if "red_flags_screen" not in state.asked:
        return NextTurn(
            question="Do you have any of these symptoms: severe chest pain, trouble breathing, sudden weakness on one side, or slurred speech?",
            rationale="Safety screening first",
            safety=[]
        )
    
    # OLDCARTS flow
    oldcarts_questions = [
        ("onset", "When did this start?"),
        ("location", "Where exactly is the problem located?"),
        ("duration", "How long does it last when it occurs?"),
        ("character", "What does it feel like? Can you describe the sensation?"),
        ("aggravating", "What makes it worse?"),
        ("relieving", "What makes it better?"),
        ("timing", "Is it constant or does it come and go?"),
        ("severity", "On a scale of 0-10, how severe is it?")
    ]
    
    for key, question in oldcarts_questions:
        if key not in state.asked:
            return NextTurn(
                question=question,
                rationale=f"OLDCARTS: {key}",
                safety=[]
            )
    
    # Final wrap-up question
    if "wrap_up" not in state.asked:
        return NextTurn(
            question="Is there anything else you'd like to tell me about your symptoms?",
            rationale="Final wrap-up",
            safety=[]
        )
    
    # Interview complete
    return NextTurn(
        question="Thank you. I have all the information I need. Let me prepare your summary.",
        rationale="Interview complete",
        safety=[],
        is_complete=True
    )

def record_answer(state: InterviewState, question_key: str, raw_answer: str) -> InterviewState:
    """Record an answer and update state."""
    
    # Add to asked list if not already there
    if question_key not in state.asked:
        state.asked.append(question_key)
    
    # Add answer
    answer_record = {
        "question_key": question_key,
        "answer": raw_answer,
        "timestamp": datetime.utcnow().isoformat()
    }
    state.answers.append(answer_record)
    
    # Update details based on question type
    if question_key in ["onset", "location", "duration", "character", "aggravating", "relieving", "timing", "severity"]:
        state.details[question_key] = raw_answer
    
    # Extract symptoms from all answers
    state.symptoms = _extract_symptoms_from_answers(state)
    
    # Check for red flags after each answer
    state.red_flags = _check_red_flags(state)
    
    # Try to pull Oura data if relevant
    state = maybe_pull_oura(state)
    
    return state

def _extract_symptoms_from_answers(state: InterviewState) -> List[str]:
    """Extract symptoms from the collected answers."""
    symptoms = []
    
    # Start with the chief complaint as the primary symptom
    if state.chief_complaint:
        symptoms.append(state.chief_complaint)
    
    # Extract symptoms from OLDCARTS answers
    for answer in state.answers:
        question_key = answer.get('question_key', '')
        answer_text = answer.get('answer', '').lower()
        
        # Extract location-specific symptoms
        if question_key == 'location' and answer_text:
            if 'head' in answer_text:
                symptoms.append('headache')
            elif 'chest' in answer_text:
                symptoms.append('chest pain')
            elif 'stomach' in answer_text or 'abdomen' in answer_text:
                symptoms.append('abdominal pain')
            elif 'back' in answer_text:
                symptoms.append('back pain')
            elif 'arm' in answer_text or 'leg' in answer_text:
                symptoms.append('limb pain')
        
        # Extract character-specific symptoms
        elif question_key == 'character' and answer_text:
            if 'sharp' in answer_text or 'stabbing' in answer_text:
                symptoms.append('sharp pain')
            elif 'dull' in answer_text or 'aching' in answer_text:
                symptoms.append('dull pain')
            elif 'burning' in answer_text:
                symptoms.append('burning sensation')
            elif 'numbness' in answer_text or 'tingling' in answer_text:
                symptoms.append('numbness/tingling')
        
        # Extract severity-related symptoms
        elif question_key == 'severity' and answer_text:
            try:
                severity = int(answer_text.split()[0])  # Extract first number
                if severity >= 7:
                    symptoms.append('severe symptoms')
                elif severity >= 4:
                    symptoms.append('moderate symptoms')
                else:
                    symptoms.append('mild symptoms')
            except:
                pass
    
    # Remove duplicates while preserving order
    seen = set()
    unique_symptoms = []
    for symptom in symptoms:
        if symptom.lower() not in seen:
            seen.add(symptom.lower())
            unique_symptoms.append(symptom)
    
    return unique_symptoms 

def _generate_comprehensive_assessment(state: InterviewState) -> str:
    """Generate a comprehensive, human-like assessment statement."""
    
    # Base assessment
    chief_complaint = state.chief_complaint.lower() if state.chief_complaint else ""
    red_flags = state.red_flags
    symptoms = state.symptoms
    
    # Determine severity level
    severity_level = "mild"
    if red_flags:
        severity_level = "urgent"
    elif any("severe" in symptom.lower() for symptom in symptoms):
        severity_level = "moderate"
    elif any("moderate" in symptom.lower() for symptom in symptoms):
        severity_level = "moderate"
    
    # Generate assessment based on chief complaint and severity
    if "chest pain" in chief_complaint:
        if severity_level == "urgent":
            return "Based on your symptoms of chest pain with associated concerning symptoms, this requires immediate medical attention. Chest pain can be a sign of serious cardiac issues and should not be ignored."
        elif severity_level == "moderate":
            return "Your chest pain symptoms appear to be moderate in severity. While not immediately life-threatening, chest pain should be evaluated by a healthcare provider to rule out serious conditions."
        else:
            return "Your chest pain appears to be mild and may be related to muscle strain, acid reflux, or anxiety. However, any chest pain should be monitored closely and evaluated if it worsens or persists."
    
    elif "headache" in chief_complaint:
        if severity_level == "urgent":
            return "Your headache symptoms are concerning and may indicate a serious underlying condition. Sudden, severe headaches require immediate medical evaluation."
        elif severity_level == "moderate":
            return "Your headache appears to be moderate in intensity. This could be related to tension, migraine, or other causes. Consider over-the-counter pain relievers and rest."
        else:
            return "Your headache appears to be mild and is likely related to tension, stress, or minor causes. Rest, hydration, and over-the-counter pain relievers may help."
    
    elif "fatigue" in chief_complaint or "tired" in chief_complaint:
        if severity_level == "urgent":
            return "Your fatigue combined with other concerning symptoms may indicate a serious underlying condition. This requires medical evaluation."
        elif severity_level == "moderate":
            return "Your fatigue appears to be moderate and may be related to stress, poor sleep, or underlying health conditions. Consider lifestyle modifications and consult your doctor if it persists."
        else:
            return "Your fatigue appears to be mild and is likely related to lifestyle factors such as stress, poor sleep, or minor illness. Rest, good nutrition, and stress management may help."
    
    elif "stomach" in chief_complaint or "abdominal" in chief_complaint or "nausea" in chief_complaint:
        if severity_level == "urgent":
            return "Your abdominal symptoms combined with concerning features require immediate medical attention. This could indicate a serious gastrointestinal or other condition."
        elif severity_level == "moderate":
            return "Your abdominal symptoms appear to be moderate and may be related to food intolerance, stress, or minor gastrointestinal issues. Monitor your symptoms and seek care if they worsen."
        else:
            return "Your abdominal symptoms appear to be mild and are likely related to dietary factors, stress, or minor gastrointestinal upset. Rest, hydration, and bland foods may help."
    
    else:
        # Generic assessment based on severity
        if severity_level == "urgent":
            return f"Based on your symptoms of {chief_complaint} and associated concerning features, this requires immediate medical attention. Please seek emergency care or contact your healthcare provider right away."
        elif severity_level == "moderate":
            return f"Your {chief_complaint} symptoms appear to be moderate in severity. While not immediately life-threatening, these symptoms should be evaluated by a healthcare provider to determine the underlying cause and appropriate treatment."
        else:
            return f"Your {chief_complaint} appears to be mild and may be related to common causes such as stress, minor illness, or lifestyle factors. Monitor your symptoms and contact your doctor if they worsen or persist for more than a few days."
    
    return "Based on the information provided, your symptoms appear to be manageable with self-care measures. However, if symptoms worsen or persist, please consult with your healthcare provider." 