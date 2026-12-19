import json

from fastapi import APIRouter, Request, UploadFile, File, Form, HTTPException, Response
from app.models.image_masking import DetectionSettings, Policy
from app.services.image_masking import MAX_BYTES
router=APIRouter(prefix='/utils/image_masking',tags=['Image Masking'])

async def execute(request,file,policy,include_image, settings, effective_policy):
    try:
        raw=await file.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise HTTPException(413,'image too large')
        if len(policy)>65536: raise HTTPException(413,'policy too large')
        parsed=Policy.model_validate_json(policy)
        options = DetectionSettings.model_validate_json(settings)
        shared_policy = json.loads(effective_policy) if effective_policy else None
        if shared_policy is not None and (not isinstance(shared_policy, dict) or shared_policy.get("version") != "2.0"):
            raise ValueError("invalid effective policy")
        async with request.app.state.masking_slots:
            return await request.app.state.masking_engine.run(raw, parsed, include_image, options, file.content_type, shared_policy)
    except HTTPException: raise
    except (ValueError,TimeoutError,OSError): raise HTTPException(422,'invalid image, policy or OCR result') from None
    except Exception: raise HTTPException(503,'masking processing failed') from None
    finally: await file.close()

@router.post('')
async def mask(request:Request,response:Response,file:UploadFile=File(...),policy:str=Form('{}'),settings:str=Form('{}'),effective_policy:str=Form('')):
    response.headers['Cache-Control']='no-store'
    return await execute(request,file,policy,True,settings,effective_policy)

@router.post('/detect')
async def detect(request:Request,response:Response,file:UploadFile=File(...),policy:str=Form('{}'),settings:str=Form('{}'),effective_policy:str=Form('')):
    response.headers['Cache-Control']='no-store'
    return await execute(request,file,policy,False,settings,effective_policy)


@router.post('/render')
async def export(request: Request, file: UploadFile = File(...), plan: str = Form(...)):
    import asyncio
    import json

    from app.services.image_masking import render_plan

    try:
        raw = await file.read(MAX_BYTES+1)
        regions = json.loads(plan)
        if not isinstance(regions, list) or len(regions) > 2400:
            raise ValueError('invalid export plan')
        async with request.app.state.masking_slots:
            output = await asyncio.to_thread(render_plan, raw, regions, file.content_type)
        return Response(output, media_type='image/png', headers={'Cache-Control': 'no-store'})
    except (ValueError, KeyError, TypeError, OSError):
        raise HTTPException(422, 'invalid export plan') from None
    finally:
        await file.close()
