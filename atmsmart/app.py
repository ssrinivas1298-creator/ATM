import os
import uuid
import datetime
from flask import Flask, render_template, request, redirect, url_for, session, flash
import boto3
from werkzeug.security import check_password_hash, generate_password_hash
from pathlib import Path
from dotenv import load_dotenv

env_path = Path(__file__).parent / '.env'
load_dotenv(dotenv_path=env_path)

app = Flask(__name__)
app.secret_key = os.getenv('FLASK_SECRET_KEY', 'fallback_secret_key')

# AWS Configuration (Reads from environment variables or IAM roles on EC2)
REGION = os.getenv('AWS_DEFAULT_REGION', 'ap-south-1')
dynamodb = boto3.resource('dynamodb', region_name=REGION)
sns = boto3.client('sns', region_name=REGION)

# DynamoDB Tables
USERS_TABLE = dynamodb.Table('ATM_Users')
ATMS_TABLE = dynamodb.Table('ATM_Machines')
TRANSACTIONS_TABLE = dynamodb.Table('ATM_Transactions')


SNS_TOPIC_ARN = os.getenv('SNS_TOPIC_ARN')

def send_smart_alert(atm_id, alert_type, current_balance=None, location=None):
    """Sends an SNS notification for critical ATM events."""
    if not SNS_TOPIC_ARN:
        return
    
    subject = f"Smart ATM ALERT: {alert_type} - {atm_id}"
    if alert_type == "LOW_CASH":
        message = f"URGENT: Low cash alert for {atm_id} ({location}). Current balance: ₹{current_balance:,.2f}. Please schedule a refill."

    elif alert_type == "ATM_OFFLINE":
        message = f"CRITICAL: ATM {atm_id} ({location}) is now OFFLINE or in Maintenance mode. Investigation required."
    else:
        message = f"Alert for {atm_id}: {alert_type}"

    try:
        sns.publish(TopicArn=SNS_TOPIC_ARN, Message=message, Subject=subject)
        print(f"Smart alert sent: {alert_type} for {atm_id}")
    except Exception as e:
        print(f"Error sending smart alert: {e}")


# Helper decorator or function for role checking
def check_role(required_role):
    if 'username' not in session:
        return False
    return session.get('role') == required_role

@app.route('/login')
def login_redirect():
    return redirect(url_for('login'))

@app.route('/', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        try:
            response = USERS_TABLE.get_item(Key={'username': username})
            user = response.get('Item')
            
            if user and check_password_hash(user['password'], password):
                session['username'] = user['username']
                session['role'] = user['role']
                

                
                flash('Login successful!', 'success')
                if user['role'] == 'admin':
                    return redirect(url_for('admin_dashboard'))
                elif user['role'] == 'operations':
                    return redirect(url_for('operations_dashboard'))
                elif user['role'] == 'viewer':
                    return redirect(url_for('viewer_dashboard'))
                else:
                    return redirect(url_for('customer_portal'))

            else:
                flash('Invalid username or password', 'error')
        except Exception as e:
            flash(f'Database error: {e}', 'error')
            
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        email = request.form.get('email')
        role = request.form.get('role')
        
        try:
            # Check if user exists
            response = USERS_TABLE.get_item(Key={'username': username})
            if 'Item' in response:
                flash('Username already exists.', 'error')
            else:
                user_item = {
                    'username': username,
                    'password': generate_password_hash(password),
                    'email': email,
                    'role': role
                }
                if role == 'operations':
                    user_item['account_balance'] = 50000
                    
                USERS_TABLE.put_item(Item=user_item)


                flash('Registration successful! Please login.', 'success')
                return redirect(url_for('login'))
        except Exception as e:
            flash(f'Database error: {e}', 'error')
            
    return render_template('register.html')

@app.route('/forgot_password', methods=['GET', 'POST'])
def forgot_password():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        new_password = request.form.get('new_password')
        
        try:
            response = USERS_TABLE.get_item(Key={'username': username})
            user = response.get('Item')
            
            if user and user.get('email') == email:
                USERS_TABLE.update_item(
                    Key={'username': username},
                    UpdateExpression="set password = :p",
                    ExpressionAttributeValues={':p': generate_password_hash(new_password)}
                )
                flash('Password has been successfully updated.', 'success')
                return redirect(url_for('login'))
            else:
                flash('Username and Email do not match our records.', 'error')
        except Exception as e:
            flash(f'Database error: {e}', 'error')
            
    return render_template('forgot_password.html')

@app.route('/admin_dashboard')
def admin_dashboard():
    if not check_role('admin'):
        flash('Access denied. Admins only.', 'error')
        return redirect(url_for('login'))
        
    try:
        # Get all ATMs
        atms_response = ATMS_TABLE.scan()
        atms = atms_response.get('Items', [])
        
        # Get all transactions
        trans_response = TRANSACTIONS_TABLE.scan()
        transactions = trans_response.get('Items', [])
        
        # Calculate metrics
        total_available = sum(int(atm['available_balance']) for atm in atms)
        
        atm_debits = {}
        total_debited = 0
        for t in transactions:
            if t['type'] == 'debit':
                amount = int(t['amount'])
                total_debited += amount
                atm_id = t['atm_id']
                atm_debits[atm_id] = atm_debits.get(atm_id, 0) + amount
                
        # Attach debited info to ATMs for the view
        for atm in atms:
            atm['total_debited'] = atm_debits.get(atm['atm_id'], 0)
            
        return render_template('admin_dashboard.html', 
                               atms=atms, 
                               transactions=transactions,
                               total_available=total_available,
                               total_debited=total_debited)
    except Exception as e:
        flash(f'Error loading dashboard: {e}', 'error')
        return redirect(url_for('login'))

@app.route('/customer_portal', methods=['GET', 'POST'])
def customer_portal():
    # Anyone logged in can access the portal to simulate a customer
    if 'username' not in session:
        return redirect(url_for('login'))
        
    if request.method == 'POST':
        atm_id = request.form.get('atm_id')
        amount_to_debit = int(request.form.get('amount', 0))
        
        try:
            # Check current balance
            response = ATMS_TABLE.get_item(Key={'atm_id': atm_id})
            atm = response.get('Item')
            
            if atm and int(atm['available_balance']) >= amount_to_debit:
                new_balance = int(atm['available_balance']) - amount_to_debit
                
                # Update ATM balance
                ATMS_TABLE.update_item(
                    Key={'atm_id': atm_id},
                    UpdateExpression="set available_balance = :b",
                    ExpressionAttributeValues={':b': new_balance}
                )
                
                # Check for Low Cash Alert
                if new_balance < 10000:
                    send_smart_alert(atm_id, "LOW_CASH", new_balance, atm.get('location'))

                # Record transaction
                TRANSACTIONS_TABLE.put_item(Item={
                    'transaction_id': str(uuid.uuid4()),
                    'atm_id': atm_id,
                    'username': session['username'],
                    'type': 'debit',
                    'amount': amount_to_debit,
                    'timestamp': datetime.datetime.now().isoformat()
                })
                flash(f'Successfully debited ₹{amount_to_debit:,.2f} from {atm_id}.', 'success')

            else:
                flash('Insufficient balance or ATM not found.', 'error')
        except Exception as e:
            flash(f'Transaction failed: {e}', 'error')
            
    # Get all ATMs for viewing
    try:
        atms_response = ATMS_TABLE.scan()
        atms = atms_response.get('Items', [])
        # Only show Active ATMs to customers
        active_atms = [a for a in atms if a['status'] == 'Active']
        atm_count = len(active_atms)
    except Exception as e:
        active_atms = []
        atm_count = 0
        flash(f'Error loading ATMs: {e}', 'error')

    return render_template('customer_portal.html', atms=active_atms, atm_count=atm_count)

@app.route('/operations_dashboard', methods=['GET', 'POST'])
def operations_dashboard():
    if not check_role('operations'):

        flash('Access denied. Operations only.', 'error')
        return redirect(url_for('login'))
        
    username = session.get('username')
    
    if request.method == 'POST':
        atm_id = request.form.get('atm_id')
        amount_to_insert = request.form.get('amount')
        new_status = request.form.get('status')
        
        try:
            # Check current ATM
            response = ATMS_TABLE.get_item(Key={'atm_id': atm_id})
            atm = response.get('Item')
            
            # Check Operator Balance
            user_response = USERS_TABLE.get_item(Key={'username': username})
            operator = user_response.get('Item')
            current_op_balance = int(operator.get('account_balance', 0))

            if atm:
                if amount_to_insert:
                    amt = int(amount_to_insert)
                    if current_op_balance < amt:
                        flash('Insufficient funds in your operation account.', 'error')
                    else:
                        new_balance = int(atm['available_balance']) + amt
                        new_op_balance = current_op_balance - amt

                        # Update ATM balance
                        ATMS_TABLE.update_item(
                            Key={'atm_id': atm_id},
                            UpdateExpression="set available_balance = :b",
                            ExpressionAttributeValues={':b': new_balance}
                        )
                        
                        # Update Operator balance
                        USERS_TABLE.update_item(
                            Key={'username': username},
                            UpdateExpression="set account_balance = :b",
                            ExpressionAttributeValues={':b': new_op_balance}
                        )

                        # Record transaction
                        TRANSACTIONS_TABLE.put_item(Item={
                            'transaction_id': str(uuid.uuid4()),
                            'atm_id': atm_id,
                            'username': username,
                            'type': 'insert',
                            'amount': amt,
                            'timestamp': datetime.datetime.now().isoformat()
                        })
                        flash(f'Successfully inserted ₹{amt:,.2f} into {atm_id}. Your new account balance: ₹{new_op_balance:,.2f}', 'success')
                
                if new_status:
                    ATMS_TABLE.update_item(
                        Key={'atm_id': atm_id},
                        UpdateExpression="set #s = :s",
                        ExpressionAttributeNames={'#s': 'status'},
                        ExpressionAttributeValues={':s': new_status}
                    )
                    if new_status == 'Maintenance':
                        send_smart_alert(atm_id, "ATM_OFFLINE", location=atm.get('location'))
                    flash(f'Status for {atm_id} updated to {new_status}.', 'success')
            else:
                flash('ATM not found.', 'error')
        except Exception as e:
            flash(f'Operation failed: {e}', 'error')
            
    # Get all ATMs and current operator balance
    try:
        atms_response = ATMS_TABLE.scan()
        atms = atms_response.get('Items', [])
        
        user_response = USERS_TABLE.get_item(Key={'username': username})
        operator = user_response.get('Item')
        print(f"DEBUG: Dashboard for user {username}, operator data: {operator}")
        op_balance = operator.get('account_balance', 0) if operator else 0

    except Exception as e:
        atms = []
        op_balance = 0
        flash(f'Error loading data: {e}', 'error')

    return render_template('operations_dashboard.html', atms=atms, op_balance=op_balance)


@app.route('/viewer_dashboard', methods=['GET', 'POST'])
def viewer_dashboard():
    if not check_role('viewer'):
        flash('Access denied. Viewers only.', 'error')
        return redirect(url_for('login'))
        
    checked_atm = None
    error_msg = None
    
    if request.method == 'POST':
        check_atm_id = request.form.get('check_atm_id')
        try:
            response = ATMS_TABLE.get_item(Key={'atm_id': check_atm_id})
            checked_atm = response.get('Item')
            if not checked_atm:
                error_msg = f"ATM ID '{check_atm_id}' not found."
        except Exception as e:
            error_msg = f"Error fetching ATM details: {e}"
            
    # Get all ATMs for the overview table
    try:
        atms_response = ATMS_TABLE.scan()
        atms = atms_response.get('Items', [])
    except Exception as e:
        atms = []
        flash(f'Error loading ATMs: {e}', 'error')

    return render_template('viewer_dashboard.html', 
                           atms=atms, 
                           checked_atm=checked_atm, 
                           error_msg=error_msg)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)

