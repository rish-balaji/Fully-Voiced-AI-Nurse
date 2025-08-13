# AI Nurse - Integrated Dashboard

An intelligent healthcare assistant with voice interaction and Oura integration that follows OLDCARTS methodology for patient interviews.

## Features

- 🎤 **Voice Interaction**: Speech-to-text and text-to-speech capabilities
- 🤖 **AI Interview Agent**: Intelligent medical interview following OLDCARTS methodology
- 🚨 **Safety Screening**: Red-flag detection for urgent care situations
- 📊 **Oura Integration**: Real-time health data from Oura Ring
- 📋 **FHIR R4 Compliance**: Standard healthcare data format
- 🔒 **PHI Protection**: Built-in privacy protection
- 📝 **SOAP Notes**: Automated medical documentation

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Environment Setup

Copy `.env.example` to `.env` and configure:

```bash
cp .env .env.example
```

Edit `.env`:
```ini
ALLOW_PHI=false
OURA_PERSONAL_TOKEN=your_oura_token_here
```

### 3. Run the Application

```bash
python integrated_ehr_ai_nurse.py
```

Visit `http://localhost:5001` to access the dashboard.

## Voice Features

### Voice Input/Output
- **Speech Recognition**: Speak your answers instead of typing
- **Text-to-Speech**: Hear questions read aloud automatically
- **Voice Commands**: Control the interview with voice commands
- **Auto-submit**: Answers are automatically submitted after speaking

### Voice Commands
- **"Repeat"**: Hear the current question again
- **"Help"**: Get voice assistance and instructions
- **"Stop"**: End the interview session
- **"Summary"**: Get a voice summary of your assessment

### Voice Settings
- **Voice Selection**: Choose from available system voices
- **Speed Control**: Adjust speech rate (0.5x to 2x)
- **Auto-speak**: Questions are automatically spoken
- **Visual Feedback**: Real-time status indicators

## API Endpoints

### Interview Management

- `POST /api/agent/session` - Start new interview
- `POST /api/agent/next` - Get next question
- `POST /api/agent/answer` - Submit answer
- `GET /api/agent/summary` - Get interview summary

### Voice Processing

- `POST /api/agent/voice/command` - Process voice commands

### Oura Integration

- `POST /api/agent/oura/link` - Link Oura token to patient

## Usage

1. **Start Interview**: Click "Start Interview" and enter chief complaint
2. **Voice Interaction**: Use microphone button to speak answers
3. **Hear Questions**: Click speaker button or let auto-speak read questions
4. **Voice Commands**: Say "help", "repeat", "stop", or "summary"
5. **Safety Alerts**: System detects red flags automatically
6. **Oura Data**: Health metrics integrated when relevant
7. **Summary**: Get SOAP note and disposition

## OLDCARTS Methodology

The interview follows the standard medical history format:

- **O**nset: When did symptoms start?
- **L**ocation: Where is the problem?
- **D**uration: How long does it last?
- **C**haracter: What does it feel like?
- **A**ggravating: What makes it worse?
- **R**elieving: What makes it better?
- **T**iming: Constant or intermittent?
- **S**everity: Scale of 0-10

## Red Flag Detection

The system automatically detects urgent situations:

- Chest pain + associated symptoms (SOB, sweating, nausea)
- Sudden neurological symptoms (weakness, facial droop, slurred speech)

## Oura Integration

When relevant keywords are detected (fatigue, sleep, headache, etc.), the system:

1. Fetches Oura data (readiness, sleep, activity)
2. Integrates metrics into assessment
3. Updates every 2 hours maximum

## FHIR Compliance

All patient data is stored in FHIR R4 format:

- **Encounter**: Visit information
- **QuestionnaireResponse**: Interview answers
- **SOAP Notes**: Structured medical documentation

## Security

- PHI redaction enabled by default
- Environment-based configuration
- No persistent database (in-memory storage for MVP)

## Browser Compatibility

Voice features require a modern browser with Web Speech API support:
- Chrome/Chromium (recommended)
- Safari (limited support)
- Firefox (limited support)
- Edge (limited support)

## Development

### Project Structure

```
├── integrated_ehr_ai_nurse.py  # Main Flask application
├── agent.py                    # Interview state machine
├── fhir.py                     # FHIR R4 mappers
├── oura_integration.py         # Oura API client
├── templates/
│   └── integrated_dashboard.html
├── requirements.txt
├── .env
└── README.md
```

### Testing

Test the API endpoints:

```bash
# Start session
curl -X POST http://localhost:5001/api/agent/session \
  -H "Content-Type: application/json" \
  -d '{"chief_complaint":"headache"}'

# Get next question
curl -X POST http://localhost:5001/api/agent/next \
  -H "Content-Type: application/json" \
  -d '{"encounter_id":"<id>"}'

# Submit answer
curl -X POST http://localhost:5001/api/agent/answer \
  -H "Content-Type: application/json" \
  -d '{"encounter_id":"<id>","key":"onset","text":"When did this start?","answer":"Yesterday"}'

# Voice command
curl -X POST http://localhost:5001/api/agent/voice/command \
  -H "Content-Type: application/json" \
  -d '{"encounter_id":"<id>","command":"help"}'
```

## License

This project is for educational and demonstration purposes. Not intended for clinical use without proper validation and regulatory approval. 