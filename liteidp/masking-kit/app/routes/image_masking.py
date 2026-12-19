from fastapi import APIRouter, Request, UploadFile, File, Form, HTTPException, Response
from app.models.image_masking import Policy
from app.services.image_masking import MAX_BYTES
router=APIRouter(prefix='/utils/image_masking',tags=['Image Masking'])

async def execute(request,file,policy,include_image):
    try:
        raw=await file.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise HTTPException(413,'image too large')
        if len(policy)>65536: raise HTTPException(413,'policy too large')
        parsed=Policy.model_validate_json(policy)
        async with request.app.state.masking_slots:
            return await request.app.state.masking_engine.run(raw,parsed,include_image)
    except HTTPException: raise
    except (ValueError,TimeoutError): raise HTTPException(422,'invalid image, policy or OCR result') from None
    except Exception: raise HTTPException(503,'masking processing failed') from None
    finally: await file.close()

@router.post('')
async def mask(request:Request,response:Response,file:UploadFile=File(...),policy:str=Form('{}')):
    response.headers['Cache-Control']='no-store'
    return await execute(request,file,policy,True)

@router.post('/detect')
async def detect(request:Request,response:Response,file:UploadFile=File(...),policy:str=Form('{}')):
    response.headers['Cache-Control']='no-store'
    return await execute(request,file,policy,False)
