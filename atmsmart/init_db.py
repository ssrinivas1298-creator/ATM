import boto3
from botocore.exceptions import ClientError
from werkzeug.security import generate_password_hash
import time
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

# Use a local endpoint if you have dynamodb-local, otherwise uses real AWS (needs credentials)
dynamodb = boto3.client('dynamodb', region_name='ap-south-1')
dynamodb_resource = boto3.resource('dynamodb', region_name='ap-south-1')

def create_table(table_name, key_schema, attribute_definitions):
    try:
        print(f"Creating table {table_name}...")
        table = dynamodb_resource.create_table(
            TableName=table_name,
            KeySchema=key_schema,
            AttributeDefinitions=attribute_definitions,
            BillingMode='PAY_PER_REQUEST'
        )
        table.meta.client.get_waiter('table_exists').wait(TableName=table_name)
        print(f"Table {table_name} created successfully.")
    except ClientError as e:
        if e.response['Error']['Code'] == 'ResourceInUseException':
            print(f"Table {table_name} already exists.")
        else:
            print(f"Error creating table {table_name}: {e}")

def initialize_database():
    # 1. Users Table
    create_table(
        'ATM_Users',
        [{'AttributeName': 'username', 'KeyType': 'HASH'}],
        [{'AttributeName': 'username', 'AttributeType': 'S'}]
    )

    # 2. ATMs Table
    create_table(
        'ATM_Machines',
        [{'AttributeName': 'atm_id', 'KeyType': 'HASH'}],
        [{'AttributeName': 'atm_id', 'AttributeType': 'S'}]
    )

    # 3. Transactions Table
    create_table(
        'ATM_Transactions',
        [{'AttributeName': 'transaction_id', 'KeyType': 'HASH'}],
        [{'AttributeName': 'transaction_id', 'AttributeType': 'S'}]
    )



    print("Waiting for tables to be ready...")
    time.sleep(5) # Small buffer

    # Seed Users
    users_table = dynamodb_resource.Table('ATM_Users')
    mock_users = [
        {'username': 'admin1', 'password': generate_password_hash('adminpass'), 'role': 'admin', 'email': 'admin@example.com'},
        {'username': 'operator1', 'password': generate_password_hash('operatorpass'), 'role': 'operations', 'email': 'operator@example.com', 'account_balance': 50000}

    ]


    
    print("Seeding Users...")
    for user in mock_users:
        users_table.put_item(Item=user)
        

        
    # Seed ATMs
    atms_table = dynamodb_resource.Table('ATM_Machines')
    mock_atms = [
        {'atm_id': 'ATM-001', 'location': 'Rajahmundry', 'available_balance': 50000, 'status': 'Active'},
        {'atm_id': 'ATM-002', 'location': 'Kakinada', 'available_balance': 12000, 'status': 'Active'},
        {'atm_id': 'ATM-003', 'location': 'Rajanagaram', 'available_balance': 5000, 'status': 'Maintenance'}
    ]
    
    print("Seeding ATMs...")
    for atm in mock_atms:
        atms_table.put_item(Item=atm)

    print("Database initialization complete.")

if __name__ == '__main__':
    print("Ensure you have AWS credentials configured before running this script.")
    initialize_database()
