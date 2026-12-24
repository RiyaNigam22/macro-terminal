from fastapi import APIRouter, Depends
from ..service import MonitoringService
from ..schemas import HealthResponse

def create_router(service:MonitoringService|None=None):
    router=APIRouter(prefix='/api/v1/monitoring',tags=['Monitoring'])
    svc=service or MonitoringService()
    @router.get('/health',response_model=HealthResponse)
    def health():return svc.snapshot()
    @router.get('/database')
    def database():return svc.snapshot().database
    @router.get('/alerts')
    def alerts():return svc.snapshot().alerts
    @router.get('/incidents')
    def incidents(limit:int=100):return svc.stored_alerts(max(1,min(limit,500)))
    @router.get('/executions')
    def executions(limit:int=10):return svc.executions(max(1,min(limit,100)))
    return router
router=create_router()
