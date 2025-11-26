import os
import datetime
import uuid
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, abort, send_file
from flask_sqlalchemy import SQLAlchemy
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail



CUSTOM_API_KEY = "" 

CUSTOM_SENDER_EMAIL = "m.akshitha537@gmail.com" 


app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-key-for-training-only')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///training.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Logic to handle the keys
if CUSTOM_API_KEY != "PASTE_YOUR_KEY_HERE":
    SENDGRID_API_KEY = CUSTOM_API_KEY
else:
    SENDGRID_API_KEY = os.environ.get('SENDGRID_API_KEY', '')

if CUSTOM_SENDER_EMAIL != "PASTE_YOUR_EMAIL_HERE":
    SENDER_EMAIL = CUSTOM_SENDER_EMAIL
else:
    SENDER_EMAIL = os.environ.get('SENDER_EMAIL', 'security-training@example.com')

db = SQLAlchemy(app)

# --- Database Models ---

class Campaign(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    status = db.Column(db.String(20), default='Active')
    targets = db.relationship('Target', backref='campaign', lazy=True, cascade="all, delete-orphan")

class Target(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = db.Column(db.String(120), nullable=False)
    campaign_id = db.Column(db.Integer, db.ForeignKey('campaign.id'), nullable=False)
    sent = db.Column(db.Boolean, default=False)
    opened = db.Column(db.Boolean, default=False)
    clicked = db.Column(db.Boolean, default=False)
    submitted = db.Column(db.Boolean, default=False)
    timestamp = db.Column(db.DateTime, default=datetime.datetime.utcnow)

# --- Routes ---

@app.route('/')
def dashboard():
    campaigns = Campaign.query.order_by(Campaign.created_at.desc()).all()
    stats = {
        'total_targets': Target.query.count(),
        'total_sent': Target.query.filter_by(sent=True).count(),
        'total_clicks': Target.query.filter_by(clicked=True).count(),
        'total_compromised': Target.query.filter_by(submitted=True).count()
    }
    return render_template('dashboard.html', campaigns=campaigns, stats=stats)

@app.route('/education')
def education():
    return render_template('education.html')

@app.route('/create_campaign', methods=['POST'])
def create_campaign():
    name = request.form.get('name')
    target_emails = request.form.get('targets').splitlines()
    email_subject = request.form.get('subject')
    email_body = request.form.get('body')
    
    if not name or not target_emails:
        flash('Campaign name and targets are required.', 'error')
        return redirect(url_for('dashboard'))

    new_campaign = Campaign(name=name)
    db.session.add(new_campaign)
    db.session.commit()

    sg = SendGridAPIClient(SENDGRID_API_KEY)
    
    for email in target_emails:
        email = email.strip()
        if not email: continue
        
        target = Target(email=email, campaign_id=new_campaign.id)
        db.session.add(target)
        db.session.commit()
        
        base_url = request.url_root.rstrip('/')
        tracking_pixel = f"{base_url}/track/open/{target.id}"
        phishing_link = f"{base_url}/simulation/{target.id}"
        
        final_body = email_body.replace('{link}', phishing_link)
        final_body += f'<img src="{tracking_pixel}" width="1" height="1" />'

        message = Mail(
            from_email=SENDER_EMAIL,
            to_emails=email,
            subject=email_subject,
            html_content=final_body
        )

        try:
            if SENDGRID_API_KEY:
                response = sg.send(message)
                print(f"Sent to {email} | Status: {response.status_code}")
                target.sent = True
            else:
                print(f"\n[SIMULATION MODE] Email to {email}\n[LINK]: {phishing_link}\n")
                target.sent = True 
        except Exception as e:
            print(f"Error sending to {email}: {e}")
            
        db.session.commit()

    flash(f'Campaign "{name}" created.', 'success')
    return redirect(url_for('dashboard'))

@app.route('/delete_campaign/<int:campaign_id>', methods=['POST'])
def delete_campaign(campaign_id):
    campaign = Campaign.query.get_or_404(campaign_id)
    db.session.delete(campaign)
    db.session.commit()
    flash(f'Campaign "{campaign.name}" deleted.', 'info')
    return redirect(url_for('dashboard'))

@app.route('/track/open/<target_id>')
def track_open(target_id):
    target = Target.query.get(target_id)
    if target and not target.opened:
        target.opened = True
        db.session.commit()
    return send_file('static/pixel.png', mimetype='image/png') if os.path.exists('static/pixel.png') else ('', 204)

@app.route('/simulation/<target_id>', methods=['GET', 'POST'])
def simulation(target_id):
    target = Target.query.get_or_404(target_id)

    # 1. Track Click (GET Request)
    if request.method == 'GET':
        print(f"\n--- DEBUG: LINK CLICKED by {target.email} ---")
        if not target.clicked:
            target.clicked = True
            db.session.add(target)  # <--- FORCE ADD TO SESSION
            db.session.commit()
            print("--- DEBUG: Database Updated (Clicked = True) ---\n")
        return render_template('simulation.html', step='login', target_id=target_id)

    # 2. Track Submission (POST Request)
    if request.method == 'POST':
        print(f"\n--- DEBUG: CREDENTIALS ENTERED by {target.email} ---")
        if not target.submitted:
            target.submitted = True
            db.session.add(target)  # <--- FORCE ADD TO SESSION
            db.session.commit()
            print("--- DEBUG: Database Updated (Submitted = True) ---\n")
        return render_template('simulation.html', step='education')

@app.route('/campaign/<int:campaign_id>')
def view_campaign(campaign_id):
    campaign = Campaign.query.get_or_404(campaign_id)
    return render_template('dashboard.html', view_campaign=campaign)

if __name__ == '__main__':
    if not os.path.exists('static'):
        os.makedirs('static')
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)