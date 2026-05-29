from typing_extensions import TypedDict

class FactoryState(TypedDict):
    equipment_id: str

    temperature: float
    vibration:   float
    current:     float

    temperature_history: list
    vibration_history:   list
    current_history:     list

    temp_status:    str
    vib_status:     str
    current_status: str

    status: str

    failure_cause: str

    similar_histories: list

    action_result: str

    llm_analysis: str

    report: str
