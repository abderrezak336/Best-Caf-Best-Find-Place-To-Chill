from flask import Flask, url_for
from flask import jsonify, render_template, request, redirect, flash
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin, login_user, LoginManager, current_user, logout_user, login_required


app = Flask(__name__)
app.config['SECRET_KEY'] = '8BYkEfBA6O6donzWlSihBXox7C0sKR6b'


#Connect to Database
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///cafes.db'
db = SQLAlchemy()
db.init_app(app)


def check(result):
    if result:
        return "assets/true.png"
    else:
        return "assets/false.png"



#Cafe TABLE Configuration
class Cafe(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(250), unique=True, nullable=False)
    map_url = db.Column(db.String(500), nullable=False)
    img_url = db.Column(db.String(500), nullable=False)
    location = db.Column(db.String(250), nullable=False)
    seats = db.Column(db.String(250), nullable=False)
    has_toilet = db.Column(db.Boolean, nullable=False)
    has_wifi = db.Column(db.Boolean, nullable=False)
    has_sockets = db.Column(db.Boolean, nullable=False)
    can_take_calls = db.Column(db.Boolean, nullable=False)
    coffee_price = db.Column(db.String(250), nullable=True)

    def to_dict(self):

        #loop through each column in the data record
        return {column.name: getattr(self, column.name) for column in self.__table__.columns}


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(500))


with app.app_context():
    db.create_all()

login_manager = LoginManager()

#intilize login manager
login_manager.init_app(app)

@login_manager.user_loader
def load_user(user_id):
    return db.get_or_404(User, user_id)


@app.route("/login", methods=["POST", "GET"])
def login():
    if request.method == "POST":
        data = request.form
        result = db.session.execute(db.select(User).where(User.email == data["email"]))
        user = result.scalar()
        if not user:
            flash("the email you've entered is incorrect")
            return redirect(url_for("login"))
        elif not check_password_hash(user.password, data["password"]):
            flash("the password you've entered is incorrect")
            return redirect(url_for("login"))
        else:
            login_user(user)
            return redirect(url_for("home"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    logout_user()
    return redirect(url_for("home"))

@app.route("/")
def home():
    return render_template("index.html", places=get_all(), current_user=current_user)


@app.route("/toggle", methods=["POST"])
def toggle():
    data = request.get_json()
    filters = data.get('filters')

    # Filter cafes based on the selected features
    query = db.session.query(Cafe)

    if filters['wifi'] == 'on':
        query = query.filter(Cafe.has_wifi.is_(True))
    if filters['sockets'] == 'on':
        query = query.filter(Cafe.has_sockets.is_(True))
    if filters['calls'] == 'on':
        query = query.filter(Cafe.can_take_calls.is_(True))
    if filters['toilet'] == 'on':
        query = query.filter(Cafe.has_toilet.is_(True))

    filtered_cafes = query.all()
    cafe_list = [cafe.to_dict() for cafe in filtered_cafes]

    return jsonify(cafes=cafe_list)


def get_all():
    all_cafes = db.session.query(Cafe).all()
    return [cafe.to_dict() for cafe in all_cafes]


@app.route("/cafe/<int:cafe_id>")
def show_cafe(cafe_id):
    requested_post = db.get_or_404(Cafe, cafe_id)
    sockets = check(requested_post.has_sockets)
    wifi = check(requested_post.has_wifi)
    toilet = check(requested_post.has_toilet)
    call = check(requested_post.can_take_calls)
    return render_template("cafe.html", post=requested_post,
                           has_sockets=sockets, has_wifi=wifi, has_toilet=toilet, can_take_call=call)



@app.route("/search", methods=["GET"])
def search():
    query_location = request.args.get("loc")
    result = db.session.execute(db.select(Cafe).where(Cafe.location == query_location))
    all_cafes = result.scalars().all()
    if all_cafes:
        return jsonify(cafes=[cafe.to_dict() for cafe in all_cafes])
    else:
        return jsonify(error={"Not Found": "Sorry, we don't have a cafe at that location."})



# HTTP POST - Create Record
@app.route("/add", methods=["POST", "GET"])
def post_new_cafe():
    if request.method == "POST":
        data = request.form
        new_cafe = Cafe(
            name=data["name"],
            map_url=data['map_url'],
            img_url=data["img_url"],
            location=data["loc"],
            has_sockets=True if data.get("sockets") else False,  # Updated this line
            has_toilet=True if data.get("toilet") else False,  # Similarly update other checkboxes
            has_wifi=True if data.get("wifi") else False,
            can_take_calls=True if data.get("calls") else False,
            seats=data["seats"],
            coffee_price=data["coffee_price"],
        )
        db.session.add(new_cafe)
        db.session.commit()
        return redirect(url_for("home"))
    return render_template("add.html")


@app.route("/all_cafes")
@login_required
def all_cafes():
    return render_template("modifie.html", all=get_all())



@app.route("/update-cafe/<cafe_id>", methods=["POST", "GET"])
@login_required
def update_cafe(cafe_id):
    cafe = db.get_or_404(Cafe, cafe_id)
    if request.method == "POST":
        data = request.form
        cafe.name = data["name"]  # No tuple here
        cafe.map_url = data["map_url"]
        cafe.img_url = data["img_url"]
        cafe.location = data["loc"]
        cafe.has_sockets = "sockets" in data  # This will return a boolean value
        cafe.has_toilet = "toilet" in data  # Boolean value, not a tuple
        cafe.has_wifi = "wifi" in data  # Boolean value
        cafe.can_take_calls = "calls" in data  # Boolean value
        cafe.seats = int(data["seats"])  # Convert text input to integer
        cafe.coffee_price = data["coffee_price"]  # No tuple here
        db.session.commit()
        return redirect(url_for("home"))
    return render_template("update.html", cafe=cafe)





# HTTP DELETE - Delete Record
@app.route("/report-closed/<int:cafe_id>", methods=["DELETE", "POST", "GET"])
@login_required
def delete_cafe(cafe_id):
        cafe = db.get_or_404(Cafe, cafe_id)
        if cafe:
            db.session.delete(cafe)
            db.session.commit()
        return redirect(url_for("all_cafes"))








if __name__ == '__main__':
    app.run(debug=True)
