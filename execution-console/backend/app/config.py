from pydantic import BaseModel


class Settings(BaseModel):
    service_name: str = "execution-console"
    api_title: str = "Execution Console API"
    api_version: str = "0.1.0"


settings = Settings()
