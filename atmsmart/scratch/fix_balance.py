import boto3
import os
from dotenv import load_dotenv
from pathlib import Path

# Load from parent directory
env_path = Path(__file__).parent.parent / '.env'
load_dotenv(dotenv_path=env_path)

print(f"Loading env from: {env_path}")

dynamodb = boto3.resource('dynamodb', region_name=os.getenv('AWS_DEFAULT_REGION', 'ap-south-1'))
table = dynamodb.Table('ATM_Users')

# Force update operator1 balance
try:
    table.update_item(
        Key={'username': 'operator1'},
        UpdateExpression="SET account_balance = :b",
        ExpressionAttributeValues={':b': 50000}
    )
    print("Successfully updated operator1 balance to 50000")
    
    # Verify
    res = table.get_item(Key={'username': 'operator1'})
    print(f"New state: {res.get('Item')}")
except Exception as e:
    print(f"Error: {e}")
