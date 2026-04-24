import boto3
import os
from dotenv import load_dotenv
from pathlib import Path

env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

dynamodb = boto3.resource('dynamodb', region_name=os.getenv('AWS_DEFAULT_REGION', 'ap-south-1'))
table = dynamodb.Table('ATM_Users')

response = table.get_item(Key={'username': 'operator1'})
print(f"Operator1 Data: {response.get('Item')}")
