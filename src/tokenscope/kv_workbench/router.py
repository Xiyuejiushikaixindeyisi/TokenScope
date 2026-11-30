"""Standalone FastAPI router for /monitoring/kv-workbench/* (KV-S0 1.0.0)."""

from collections.abc import Iterator
from typing import Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse

from tokenscope.kv_workbench.contracts import (
    AnalysisDataView,
    AnalysisReceipt,
    AnalysisSubmit,
    AppidProfilePage,
    CatalogPage,
    ComparisonKind,
    ComparisonReceipt,
    ComparisonResults,
    ComparisonSubmit,
    ErrorEnvelope,
    HotspotDetail,
    HotspotPage,
    LayoutMatrixResponse,
    ScopePlanReceipt,
    ScopePlanSubmit,
)
from tokenscope.kv_workbench.service import KvWorkbenchService
from tokenscope.monitoring.view_models import QueryDecimal


def router(service: KvWorkbenchService) -> APIRouter:
    def guard(request: Request, response: Response) -> None:
        service.base.views.guard(request.headers.get("x-tokenscope-instance-id"))
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-TokenScope-Instance-Id"] = service.service_id

    api = APIRouter(
        prefix="/monitoring/kv-workbench",
        dependencies=[Depends(guard)],
        responses={code: {"model": ErrorEnvelope} for code in (404, 409, 422, 503)},
    )

    @api.get("/layouts", response_model=LayoutMatrixResponse)
    def get_layouts() -> LayoutMatrixResponse:
        return service.layouts()

    @api.post("/scope-plans", response_model=ScopePlanReceipt, status_code=202)
    def submit_scope_plan(body: ScopePlanSubmit, response: Response) -> ScopePlanReceipt:
        receipt = service.submit_scope_plan(body)
        if receipt.reused:
            response.status_code = 200
        return receipt

    @api.get("/scope-plans/{plan_id}", response_model=ScopePlanReceipt)
    def get_scope_plan(plan_id: str) -> ScopePlanReceipt:
        return service.get_scope_plan(plan_id)

    @api.post("/analyses", response_model=AnalysisReceipt, status_code=202)
    def submit_analysis(body: AnalysisSubmit, response: Response) -> AnalysisReceipt:
        receipt = service.submit_analysis(body)
        if receipt.reused:
            response.status_code = 200
        return receipt

    @api.get("/analyses/{analysis_id}", response_model=AnalysisReceipt)
    def get_analysis(analysis_id: str) -> AnalysisReceipt:
        return service.get_analysis(analysis_id)

    @api.get("/catalog", response_model=CatalogPage)
    def catalog(
        offset: QueryDecimal = 0,
        limit: int = 100,
        catalog_revision: QueryDecimal | None = None,
    ) -> CatalogPage:
        return service.catalog(
            offset=int(offset),
            limit=limit,
            catalog_revision=int(catalog_revision) if catalog_revision is not None else None,
        )

    @api.get(
        "/analyses/{analysis_id}/instances/{instance_uuid}/data", response_model=AnalysisDataView
    )
    def get_analysis_data(analysis_id: str, instance_uuid: str) -> AnalysisDataView:
        return service.get_analysis_data(analysis_id, instance_uuid)

    @api.get(
        "/analyses/{analysis_id}/instances/{instance_uuid}/appids",
        response_model=AppidProfilePage,
    )
    def get_appid_profiles(analysis_id: str, instance_uuid: str) -> AppidProfilePage:
        return service.get_appid_profiles(analysis_id, instance_uuid)

    @api.get(
        "/analyses/{analysis_id}/instances/{instance_uuid}/hotspots",
        response_model=HotspotPage,
    )
    def get_hotspots(
        analysis_id: str,
        instance_uuid: str,
        appid: str | None = None,
        sort: Literal["reuse", "tokens", "credited_tokens"] = "reuse",
        offset: QueryDecimal = 0,
        limit: int = 100,
    ) -> HotspotPage:
        return service.get_hotspots(
            analysis_id,
            instance_uuid,
            appid=appid,
            sort=sort,
            offset=int(offset),
            limit=limit,
        )

    @api.get(
        "/analyses/{analysis_id}/instances/{instance_uuid}/hotspots/{hotspot_id}",
        response_model=HotspotDetail,
    )
    def get_hotspot_detail(analysis_id: str, instance_uuid: str, hotspot_id: str) -> HotspotDetail:
        return service.get_hotspot_detail(analysis_id, instance_uuid, hotspot_id)

    @api.post("/comparisons", response_model=ComparisonReceipt, status_code=202)
    def submit_comparison(body: ComparisonSubmit, response: Response) -> ComparisonReceipt:
        receipt = service.submit_comparison(body)
        if receipt.reused:
            response.status_code = 200
        return receipt

    @api.get("/comparisons/{comparison_id}", response_model=ComparisonReceipt)
    def get_comparison(comparison_id: str) -> ComparisonReceipt:
        return service.get_comparison(comparison_id)

    @api.get("/comparisons/{comparison_id}/results", response_model=ComparisonResults)
    def get_comparison_results(comparison_id: str) -> ComparisonResults:
        return service.get_comparison_results(comparison_id)

    @api.get(
        "/analyses/{analysis_id}/instances/{instance_uuid}/comparisons/latest",
        response_model=ComparisonResults,
    )
    def get_latest_comparison_results(
        analysis_id: str,
        instance_uuid: str,
        comparison_kind: ComparisonKind,
    ) -> ComparisonResults:
        return service.get_latest_comparison_results(analysis_id, instance_uuid, comparison_kind)

    @api.get("/comparisons/{comparison_id}/export")
    def export_comparison(comparison_id: str) -> StreamingResponse:
        results = service.get_comparison_results(comparison_id)
        payload = results.model_dump_json(indent=2).encode("utf-8")

        def chunks() -> Iterator[bytes]:
            step = 65536
            for i in range(0, len(payload), step):
                yield payload[i : i + step]

        return StreamingResponse(
            chunks(),
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{comparison_id}.json"',
                "Cache-Control": "no-store",
                "X-TokenScope-Instance-Id": service.service_id,
            },
        )

    return api
