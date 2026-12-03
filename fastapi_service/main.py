from fastapi import FastAPI, HTTPException

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get('/health')
def health_check():
    return {'status': 'retired'}


@app.get('/search/')
def global_search():
    raise HTTPException(status_code=410, detail='Use the authenticated CRM search endpoints.')
