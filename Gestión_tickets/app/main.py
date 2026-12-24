from fastapi import FastAPI
from app.core.cors import configurar_cors

from app.controllers import (etl_test_controller, 
                             incident_sla_controller, 
                             requirement_sla_controller, 
                             incident_consolidated_controller,
                             requirement_consolidated_controller,
                             auth_controller,
                             home_controller, 
                             ai_chat_controller,
                             requirement_categorization_audit_controller,
                             task_consolidated_controller,
                             daily_report_controller,
                             tickets_manual_updates_controller,
                             tickets_report_times_controller,
                             change_consolidated_controller,
                             n1_cedsp_controller,
                             automatizaciones_controller,
                             automatizaciones_remote_controller,
                             )
from app.database.database import Base, engine
from app.models.import_run_model import ImportRun

app = FastAPI(title="Canvia Dashboard API", version="1.0")
configurar_cors(app)
app.include_router(etl_test_controller.router)
app.include_router(incident_sla_controller.router)
app.include_router(requirement_sla_controller.router)
app.include_router(incident_consolidated_controller.router)
app.include_router(requirement_consolidated_controller.router)
app.include_router(auth_controller.router)
app.include_router(home_controller.router)
app.include_router(ai_chat_controller.router)
app.include_router(requirement_categorization_audit_controller.router)
app.include_router(task_consolidated_controller.router)
app.include_router(daily_report_controller.router)
app.include_router(tickets_manual_updates_controller.router)
app.include_router(tickets_report_times_controller.router)
app.include_router(change_consolidated_controller.router)
app.include_router(n1_cedsp_controller.router)
app.include_router(automatizaciones_controller.router)
app.include_router(automatizaciones_remote_controller.router)

@app.get("/")
def root():

    return {
        "mensaje": "Canvia API funcionando"
    }

