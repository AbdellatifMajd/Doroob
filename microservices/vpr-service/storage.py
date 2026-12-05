import os
import time
import boto3
from io import BytesIO
from PIL import Image
from tqdm import tqdm
from dotenv import load_dotenv
from botocore.config import Config

load_dotenv()

BUCKET = os.environ["AWS_S3_BUCKET"]

s3 = boto3.client(
    "s3",
    config=Config(
        max_pool_connections=10,
        connect_timeout=10,
        read_timeout=60,
        retries={
            "max_attempts": 3,
            "mode": "standard"
        }
    )
)


# Identifie les erreurs rencontrées pendant les tentatives S3
def log_retry(response=None, caught_exception=None,
              attempts=None, **kwargs):

    if caught_exception:
        tqdm.write(
            f"[S3 ERROR] Tentative {attempts} | "
            f"{type(caught_exception).__name__} | "
            f"{caught_exception}"
        )

    elif response and response[0].status_code >= 300:
        error = response[1].get("Error", {})

        tqdm.write(
            f"[S3 ERROR] Tentative {attempts} | "
            f"HTTP {response[0].status_code} | "
            f"{error.get('Code')} | "
            f"{error.get('Message')}"
        )


s3.meta.events.register(
    "needs-retry.s3.PutObject",
    log_retry
)


# Enregistre une image dans S3 et mesure les performances
def upload_image(image, storage_key):
    start = time.perf_counter()

    response = s3.put_object(
        Bucket=BUCKET,
        Key=storage_key,
        Body=image,
        ContentType="image/jpeg"
    )

    put_time = time.perf_counter() - start

    start = time.perf_counter()

    s3.head_object(
        Bucket=BUCKET,
        Key=storage_key
    )

    head_time = time.perf_counter() - start

    retries = response["ResponseMetadata"]["RetryAttempts"]

    tqdm.write(
        f"{storage_key} | "
        f"Taille : {len(image) / 1024:.2f} KB | "
        f"PUT : {put_time:.2f}s | "
        f"HEAD : {head_time:.2f}s | "
        f"Retries : {retries}"
    )

    return storage_key


# Récupère une image depuis S3
def get_image(storage_key):
    response = s3.get_object(
        Bucket=BUCKET,
        Key=storage_key
    )

    with response["Body"] as body:
        data = body.read()

    with Image.open(BytesIO(data)) as image:
        return image.convert("RGB")


# Génère une URL temporaire pour afficher une image privée dans l'app
def presigned_url(storage_key, expires_in=3600):
    return s3.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": BUCKET,
            "Key": storage_key
        },
        ExpiresIn=expires_in
    )