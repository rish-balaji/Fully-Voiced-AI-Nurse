from datetime import datetime
from typing import Dict, Optional, List
import uuid

def new_encounter(patient_ref: Optional[str] = None) -> Dict:
    """Create a new FHIR Encounter resource."""
    encounter_id = str(uuid.uuid4())
    
    encounter = {
        "resourceType": "Encounter",
        "id": encounter_id,
        "status": "in-progress",
        "class": {
            "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
            "code": "AMB",
            "display": "ambulatory"
        },
        "period": {
            "start": datetime.utcnow().isoformat()
        }
    }
    
    if patient_ref:
        encounter["subject"] = {
            "reference": f"Patient/{patient_ref}"
        }
    
    return encounter

def questionnaire_skeleton(encounter_id: str, subject_ref: Optional[str] = None) -> Dict:
    """Create a new FHIR QuestionnaireResponse resource."""
    qr_id = str(uuid.uuid4())
    
    qr = {
        "resourceType": "QuestionnaireResponse",
        "id": qr_id,
        "status": "in-progress",
        "encounter": {
            "reference": f"Encounter/{encounter_id}"
        },
        "item": []
    }
    
    if subject_ref:
        qr["subject"] = {
            "reference": f"Patient/{subject_ref}"
        }
    
    return qr

def append_answer(qr: Dict, link_id: str, text: str, answer_text: str) -> Dict:
    """Append an answer to a QuestionnaireResponse."""
    
    # Find or create the item for this link_id
    item = None
    for existing_item in qr.get("item", []):
        if existing_item.get("linkId") == link_id:
            item = existing_item
            break
    
    if not item:
        item = {
            "linkId": link_id,
            "text": text,
            "answer": []
        }
        qr["item"].append(item)
    
    # Add the answer
    answer = {
        "valueString": answer_text
    }
    item["answer"].append(answer)
    
    return qr

def finalize_encounter(encounter: Dict) -> Dict:
    """Finalize an encounter by setting status to finished and end time."""
    encounter["status"] = "finished"
    encounter["period"]["end"] = datetime.utcnow().isoformat()
    return encounter 