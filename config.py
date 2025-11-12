import os
from dotenv import load_dotenv

load_dotenv() 

class Config:
    """Set Flask configuration from environment variables."""
    SECRET_KEY = os.environ.get('SECRET_KEY')
    FLASK_APP = os.environ.get('FLASK_APP')
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    S3_BUCKET_NAME = os.environ.get('S3_BUCKET_NAME')
    S3_LOCATION = f"https://{os.environ.get('S3_BUCKET_NAME')}.s3.amazonaws.com/"
    AWS_DEFAULT_REGION = os.environ.get('AWS_DEFAULT_REGION')