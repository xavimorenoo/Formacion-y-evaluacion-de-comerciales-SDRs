"""A clearly fictional, deterministic generator fixture; never calls a provider."""


def scenario_fixture() -> dict[str, object]:
    return {
        "title": "Descubrimiento de procesos comerciales",
        "description": (
            "Caso ficticio para explorar procesos, dificultades, impacto y beneficio "
            "antes de proponer una reunión."
        ),
        "public_brief": {
            "company_name": "Norte Industrial · ficticia",
            "sector": "Servicios industriales",
            "prospect_name": "Marta Vidal",
            "prospect_role": "Directora comercial",
            "description": (
                "Empresa ficticia que presta servicios industriales. "
                "Hablas con la responsable del equipo comercial."
            ),
            "offered_product": "Una solución para coordinar el trabajo comercial.",
        },
        "persona": {
            "personality": (
                "Profesional y prudente; aprecia preguntas concretas "
                "y rechaza propuestas prematuras."
            ),
            "response_style": "CONVERSATIONAL",
            "skepticism": 45,
            "verbosity": 50,
            "pitch_sensitivity": 55,
            "interruption_tolerance": 45,
            "technical_level": 55,
            "economic_focus": 65,
        },
        "facts": [
            {
                "key": "proceso",
                "name": "Proceso actual",
                "description": "Los comerciales coordinan las visitas mediante hojas individuales.",
                "spin_layer": "SITUATION",
                "weight": 25,
                "prerequisites": [],
            },
            {
                "key": "problema",
                "name": "Trabajo duplicado",
                "description": "El equipo duplica seguimientos al no compartir la planificación.",
                "spin_layer": "PROBLEM",
                "weight": 25,
                "prerequisites": ["proceso"],
            },
            {
                "key": "impacto",
                "name": "Impacto comercial",
                "description": (
                    "Los seguimientos duplicados retrasan ofertas y consumen horas del equipo."
                ),
                "spin_layer": "IMPLICATION",
                "weight": 25,
                "prerequisites": ["problema"],
            },
            {
                "key": "beneficio",
                "name": "Beneficio esperado",
                "description": (
                    "Una planificación compartida permitiría dedicar más tiempo "
                    "a oportunidades nuevas."
                ),
                "spin_layer": "NEED_PAYOFF",
                "weight": 25,
                "prerequisites": ["impacto"],
            },
        ],
        "objections": [
            {
                "code": "prioridad",
                "statement": "Ahora no tenemos claro que cambiar este proceso sea prioritario.",
                "trigger_interest_at_most": 35,
                "resolution_fact_keys": ["problema", "impacto"],
                "allowed_responses": [
                    "Antes de proponer nada, revisemos qué impacto tiene el proceso actual."
                ],
            }
        ],
        "outcomes": [
            {
                "outcome": "QUALIFIED_MEETING_BOOKED",
                "explanation": (
                    "Descubrir problema e implicación, escuchar el pain del prospecto "
                    "y obtener su aceptación de una reunión."
                ),
            },
            {
                "outcome": "LOST",
                "explanation": (
                    "Una propuesta prematura o insistir sin escuchar puede deteriorar "
                    "la conversación y terminar en una llamada perdida."
                ),
            },
        ],
        "review_notes": [
            "Ejemplo ficticio del modo de prueba; adapta los supuestos a la situación descrita.",
            "Revisa coherencia, brief público, grafo, objeción y desenlaces antes de publicar.",
        ],
    }
