import os
import uuid
from flask import (
    render_template, request, redirect, url_for, flash, session, current_app, Blueprint
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import boto3
from models import db, User, Listing, Claim
from functools import wraps

routes_bp = Blueprint('routes', __name__)

# --- Decorator ---
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("You must be logged in to view this page.", "error")
            return redirect(url_for('routes.login'))
        return f(*args, **kwargs)
    return decorated_function

def supplier_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("You must be logged in to view this page.", "error")
            return redirect(url_for('routes.login'))
        user = User.query.get(session['user_id'])
        if user.role != 'supplier':
            flash("You must be a supplier to access this page.", "error")
            return redirect(url_for('routes.browse'))
        return f(*args, **kwargs)
    return decorated_function

def consumer_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash("You must be logged in to view this page.", "error")
            return redirect(url_for('routes.login'))
        user = User.query.get(session['user_id'])
        if user.role != 'consumer':
            flash("You must be a consumer to access this page.", "error")
            return redirect(url_for('routes.browse'))
        return f(*args, **kwargs)
    return decorated_function

# --- S3 Helper ---
def upload_file_to_s3(file, bucket_name):
    s3 = boto3.client(
       "s3",
       region_name=os.environ.get('AWS_DEFAULT_REGION', 'us-east-1') 
    )
    
    filename = secure_filename(file.filename)
    unique_filename = uuid.uuid4().hex + '-' + filename
    
    try:
        s3.upload_fileobj(
            file,
            bucket_name,
            unique_filename,
            ExtraArgs={
                "ContentType": file.content_type
            }
        )
    except Exception as e:
        print("S3 Upload Error: ", e)
        return None

    s3_location = current_app.config.get('S3_LOCATION')
    return s3_location + unique_filename

# --- NEW Homepage Route ---
@routes_bp.route('/')
def index():
    return render_template('index.html')

# --- NEW Browse Route (was old index) ---
@routes_bp.route('/browse')
@login_required
def browse():
    listings = Listing.query.filter_by(status='Available').order_by(Listing.created_at.desc()).all()
    return render_template('browse.html', listings=listings)

# --- UPDATED Login/Register/Logout Routes ---
@routes_bp.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form['role']
        organization_name = request.form['organization_name']
        address = request.form['address']

        user_exists = User.query.filter_by(username=username).first()
        if user_exists:
            flash("Username already exists.", "error")
            return redirect(url_for('routes.register'))

        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')
        new_user = User(
            username=username, 
            password_hash=hashed_password, 
            role=role, 
            organization_name=organization_name,
            address=address
        )
        db.session.add(new_user)
        db.session.commit()

        flash("Registration successful! Please log in.", "success")
        return redirect(url_for('routes.login'))
    return render_template('register.html')

@routes_bp.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = User.query.filter_by(username=username).first()

        if not user or not user.check_password(password):
            flash("Invalid username or password.", "error")
            return redirect(url_for('routes.login'))

        session['user_id'] = user.id
        session['username'] = user.username
        session['role'] = user.role
        flash(f"Welcome back, {user.username}!", "success")
        if user.role == 'supplier':
            return redirect(url_for('routes.dashboard'))
        else:
            return redirect(url_for('routes.browse'))
    
    if 'user_id' in session:
        if session.get('role') == 'supplier':
            return redirect(url_for('routes.dashboard'))
        else:
            return redirect(url_for('routes.browse'))
        
    return render_template('login.html')

@routes_bp.route('/logout')
@login_required
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for('routes.login'))

# --- UPDATED Dashboard Route ---
@routes_bp.route('/dashboard')
@login_required
def dashboard():
    user = User.query.get(session['user_id'])
    if user.role == 'supplier':
        active_listings = Listing.query.filter_by(supplier_id=user.id, status='Available').order_by(Listing.created_at.desc()).all()
        claimed_listings = Listing.query.filter_by(supplier_id=user.id, status='Claimed').order_by(Listing.created_at.desc()).all()
        return render_template('supplier_dashboard.html', active_listings=active_listings, claimed_listings=claimed_listings)
    else:
        return redirect(url_for('routes.browse'))

# --- UPDATED New Listing Route ---
@routes_bp.route('/new_listing', methods=['GET', 'POST'])
@supplier_required
def new_listing():
    if request.method == 'POST':
        if 'image' not in request.files:
            flash("No image file provided.", "error")
            return redirect(request.url)

        file = request.files['image']
        if file.filename == '':
            flash("No image selected.", "error")
            return redirect(request.url)

        if file:
            bucket_name = current_app.config['S3_BUCKET_NAME']
            image_url = upload_file_to_s3(file, bucket_name)

            if image_url:
                new_listing = Listing(
                    title=request.form['title'],
                    description=request.form['description'],
                    quantity=request.form['quantity'],
                    supplier_id=session['user_id'],
                    image_url=image_url
                )
                db.session.add(new_listing)
                db.session.commit()
                flash("New listing created successfully!", "success")
                return redirect(url_for('routes.dashboard'))
            else:
                flash("Image upload failed.", "error")
                return redirect(request.url)

    return render_template('new_listing.html')

# --- Listing Detail and Claim Routes ---
@routes_bp.route('/listing/<int:listing_id>')
@login_required
def listing_detail(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    return render_template('listing_detail.html', listing=listing)

@routes_bp.route('/listing/<int:listing_id>/claim', methods=['POST'])
@consumer_required
def claim_listing(listing_id):
    listing = Listing.query.get_or_404(listing_id)
    if listing.status == 'Available':
        listing.status = 'Claimed'
        new_claim = Claim(
            listing_id=listing_id,
            consumer_id=session['user_id']
        )
        db.session.add(new_claim)
        db.session.commit()
        flash("Listing claimed successfully!", "success")
        return redirect(url_for('routes.my_claims'))
    else:
        flash("This listing has already been claimed.", "error")
        return redirect(url_for('routes.browse'))

@routes_bp.route('/my_claims')
@consumer_required
def my_claims():
    claims = Claim.query.filter_by(consumer_id=session['user_id']).order_by(Claim.claimed_at.desc()).all()
    return render_template('my_claims.html', claims=claims)

@routes_bp.route('/profile')
@login_required
def profile():
    user = User.query.get_or_404(session['user_id'])
    return render_template('profile.html', user=user)