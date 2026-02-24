import pandas as pd
from flask import Flask, render_template, request, redirect, url_for, session, send_file, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash, check_password_hash 
import io
import os

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///krisha_v6.db' 
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = "krisha_ultra_secure_key_123" 
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

# --- Photo Upload Configuration ---
UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

db = SQLAlchemy(app)

# --- MODELS ---
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), unique=True, nullable=False)
    password = db.Column(db.String(200), nullable=False) 
    role = db.Column(db.String(20)) # admin, employee, customer
    
    # --- Naye Business Fields ---
    phone = db.Column(db.String(15))
    company_name = db.Column(db.String(150))
    address = db.Column(db.Text)
    
    is_approved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    emp_name = db.Column(db.String(100))
    customer_name = db.Column(db.String(100))
    date = db.Column(db.String(20))
    time = db.Column(db.String(20))
    status = db.Column(db.String(20)) 
    work_report = db.Column(db.Text) 
    is_pending = db.Column(db.String(20)) 
    latitude = db.Column(db.String(50))
    longitude = db.Column(db.String(50))
    site_image = db.Column(db.String(200))

class Ticket(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    customer_name = db.Column(db.String(100))
    service_type = db.Column(db.String(50))
    description = db.Column(db.Text)
    priority = db.Column(db.String(20), default='Medium')
    status = db.Column(db.String(20), default='Pending') 
    date_raised = db.Column(db.DateTime, default=datetime.utcnow)
    assigned_to = db.Column(db.String(100), default="Not Assigned")
    scheduled_time = db.Column(db.String(50), default="-")
    work_done_summary = db.Column(db.Text, default="")

# --- ROUTES ---

@app.route('/')
def landing():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    role_type = request.args.get('role', 'customer')
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        form_role = request.form.get('role')
        
        # New Business Info Capture
        phone = request.form.get('phone')
        company = request.form.get('company_name')
        address = request.form.get('address')
        
        hashed_pw = generate_password_hash(password, method='pbkdf2:sha256')
        
        # Role Logic: Pehla user Admin hoga
        is_first = User.query.first() is None
        final_role = 'admin' if is_first else form_role
        
        # Auto-Approval: Admin aur Customer instant approve honge
        approval = True if (is_first or final_role == 'customer') else False
        
        if User.query.filter_by(email=email).first(): 
            flash("Email already registered!", "danger")
            return redirect(url_for('register', role=role_type))
            
        new_user = User(
            name=name, 
            email=email, 
            password=hashed_pw, 
            role=final_role, 
            is_approved=approval,
            phone=phone,
            company_name=company,
            address=address
        )
        db.session.add(new_user)
        db.session.commit()
        
        if approval:
            flash("Registration Successful! Please login.", "success")
        else:
            flash("Registration Successful! Wait for Admin Approval.", "info")
            
        return redirect(url_for('login', role=final_role))
    return render_template('register.html', role=role_type)

@app.route('/login', methods=['GET', 'POST'])
def login():
    role_type = request.args.get('role', 'employee')
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        user = User.query.filter_by(email=email).first()
        
        if user and check_password_hash(user.password, password):
            if not user.is_approved:
                flash("Your account is pending Admin approval.", "warning")
                return redirect(url_for('login', role=role_type))
                
            session.permanent = True
            session['user_id'] = user.id
            session['user_name'] = user.name
            session['role'] = user.role
            
            if user.role == 'admin': return redirect(url_for('admin_panel'))
            if user.role == 'customer': return redirect(url_for('customer_dashboard'))
            return redirect(url_for('employee_dashboard'))
        
        flash("Invalid Credentials!", "danger")
    return render_template('login.html', role=role_type)

@app.route('/admin')
def admin_panel():
    if session.get('role') != 'admin': return redirect(url_for('login'))
    
    # Sirf unhe dikhao jo abhi approve nahi hue hain
    pending_users = User.query.filter_by(is_approved=False).all()
    all_employees = User.query.filter_by(role='employee', is_approved=True).all()
    tickets = Ticket.query.order_by(Ticket.id.desc()).all()
    attendance = Attendance.query.order_by(Attendance.id.desc()).all()
    
    stats = {
        'total_tickets': Ticket.query.count(),
        'pending_tickets': Ticket.query.filter_by(status='Pending').count(),
        'resolved_tickets': Ticket.query.filter_by(status='Resolved').count(),
        'active_staff': User.query.filter_by(role='employee', is_approved=True).count()
    }
    
    chart_data = {
        'labels': ['Resolved', 'Pending', 'In-Progress', 'Assigned'],
        'counts': [
            Ticket.query.filter_by(status='Resolved').count(),
            Ticket.query.filter_by(status='Pending').count(),
            Ticket.query.filter_by(status='In-Progress').count(),
            Ticket.query.filter_by(status='Assigned').count()
        ]
    }
    
    return render_template('admin.html', 
                           users=pending_users, 
                           emps=all_employees, 
                           tickets=tickets, 
                           attendance=attendance, 
                           stats=stats,
                           chart_data=chart_data)

@app.route('/punch', methods=['POST'])
def punch():
    if 'user_id' not in session: return redirect(url_for('login'))
    
    status = request.form.get('status')
    c_name = request.form.get('customer_name')
    report = request.form.get('work_report', '')
    pending = request.form.get('is_pending', 'Completed')
    lat = request.form.get('lat', '0.0')
    lon = request.form.get('lon', '0.0')
    
    now = datetime.now()
    image_filename = None

    if 'site_image' in request.files:
        file = request.files['site_image']
        if file.filename != '':
            timestamp = now.strftime("%Y%m%d_%H%M%S")
            clean_name = session['user_name'].replace(" ", "_")
            image_filename = f"{clean_name}_{timestamp}.jpg"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))

    new_rec = Attendance(
        emp_name=session['user_name'], 
        customer_name=c_name, 
        date=now.strftime("%d %b %Y"),
        time=now.strftime("%I:%M %p"), 
        status=status, 
        work_report=report, 
        is_pending=pending,
        latitude=lat,
        longitude=lon,
        site_image=image_filename
    )

    if status == 'Punch-Out':
        ticket = Ticket.query.filter_by(customer_name=c_name, assigned_to=session['user_name']).filter(Ticket.status != 'Resolved').first()
        if ticket:
            ticket.work_done_summary = report
            ticket.status = 'Resolved' if pending == 'Completed' else 'In-Progress'
            
    db.session.add(new_rec)
    db.session.commit()
    flash(f"Site {status} recorded successfully!", "success")
    return redirect(url_for('employee_dashboard'))

@app.route('/export_excel')
def export_excel():
    if session.get('role') != 'admin': return "Unauthorized"
    logs = Attendance.query.all()
    data = []
    for l in logs:
        map_url = f"https://www.google.com/maps?q={l.latitude},{l.longitude}" if l.latitude != '0.0' else "No Location"
        data.append({
            "Employee": l.emp_name, "Site": l.customer_name, "Date": l.date, 
            "Time": l.time, "Status": l.status, "GPS_Location": map_url, "Work_Report": l.work_report, "Visit_Status": l.is_pending
        })
    df = pd.DataFrame(data)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
        df.to_excel(writer, index=False, sheet_name='Site_Logs')
    output.seek(0)
    return send_file(output, download_name=f"Krisha_Report_{datetime.now().strftime('%Y%m%d')}.xlsx", as_attachment=True)

@app.route('/approve_user/<int:uid>')
def approve_user(uid):
    if session.get('role') != 'admin': return "Unauthorized"
    user = User.query.get(uid)
    if user:
        user.is_approved = True
        db.session.commit()
        flash(f"User {user.name} approved!", "success")
    return redirect(url_for('admin_panel'))

@app.route('/assign_task', methods=['POST'])
def assign_task():
    if session.get('role') != 'admin': return "Unauthorized"
    t_id = request.form.get('ticket_id')
    emp_name = request.form.get('emp_name')
    s_time = request.form.get('scheduled_time')
    ticket = Ticket.query.get(t_id)
    if ticket:
        ticket.assigned_to = emp_name
        ticket.scheduled_time = s_time
        ticket.status = 'Assigned'
        db.session.commit()
        flash("Task Assigned Successfully!", "info")
    return redirect(url_for('admin_panel'))

@app.route('/customer_dashboard', methods=['GET', 'POST'])
def customer_dashboard():
    if session.get('role') != 'customer': return redirect(url_for('login'))
    if request.method == 'POST':
        new_t = Ticket(customer_name=session['user_name'], 
                       service_type=request.form.get('service_type'), 
                       priority=request.form.get('priority', 'Medium'), 
                       description=request.form.get('description'))
        db.session.add(new_t)
        db.session.commit()
        flash("Support Ticket Raised!", "success")
        return redirect(url_for('customer_dashboard'))
    my_tickets = Ticket.query.filter_by(customer_name=session['user_name']).order_by(Ticket.id.desc()).all()
    return render_template('customer_dashboard.html', tickets=my_tickets)

@app.route('/employee_dashboard')
def employee_dashboard():
    if session.get('role') != 'employee': return redirect(url_for('login'))
    my_tasks = Ticket.query.filter_by(assigned_to=session['user_name']).filter(Ticket.status != 'Resolved').all()
    today = datetime.now().strftime("%d %b %Y")
    history = Attendance.query.filter_by(emp_name=session['user_name'], date=today).all()
    return render_template('dashboard.html', tasks=my_tasks, history=history)

@app.route('/logout')
def logout():
    session.clear()
    flash("Logged out safely.", "info")
    return redirect(url_for('landing'))

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)