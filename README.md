# promo-engine

## requirements.txt
- FastAPI = web framework
- uvicorn = server
- sqlalchemy = DB ORM
- psycopg = Postgres driver
- pydantic = data validation
- pytest = tests
- httpx = test client

## docker-compose.yml

- db runs Postgres in a container
- app builds from Dockerfile and connects to db
- healthcheck ensures app waits until DB is ready

## Dockerfile
- Slim Python base, install deps first (cached layer), copy code, run uvicorn.

