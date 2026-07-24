from flask import Flask, render_template, request, redirect, session, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import os
import boto3
import uuid


app = Flask(__name__)

app.secret_key = "busbooking123"


# DynamoDB Connection

dynamodb = boto3.resource(
    "dynamodb",
    region_name="ap-south-1"
)


users_table = dynamodb.Table("Users")
buses_table = dynamodb.Table("Buses")
bookings_table = dynamodb.Table("Bookings")
admins_table = dynamodb.Table("Admins")



# ---------------- HOME ----------------

@app.route("/")
def home():

    return render_template("index.html")



# ---------------- SEARCH ----------------

@app.route("/search", methods=["GET","POST"])
def search():

    if request.method == "POST":

        source = request.form["source"]
        destination = request.form["destination"]


        response = buses_table.scan()

        buses = response.get("Items", [])


        matching_buses=[]


        for bus in buses:

            if (
                bus["Source"].lower() == source.lower()
                and
                bus["Destination"].lower() == destination.lower()
            ):

                matching_buses.append(bus)



        return render_template(
            "buses.html",
            buses=matching_buses
        )


    return render_template("search.html")



# ---------------- REGISTER ----------------

@app.route("/register", methods=["GET","POST"])
def register():

    if request.method=="POST":


        fullname=request.form["fullname"]
        email=request.form["email"]
        phone=request.form["phone"]
        password=request.form["password"]



        # duplicate email check

        response=users_table.scan()

        for user in response.get("Items",[]):

            if user["Email"]==email:

                return "Email already registered!"



        hashed_password=generate_password_hash(password)



        users_table.put_item(

            Item={

                "UserId":str(uuid.uuid4()),

                "FullName":fullname,

                "Email":email,

                "Phone":phone,

                "Password":hashed_password

            }

        )


        return redirect("/login")


    return render_template("register.html")




# ---------------- LOGIN ----------------


@app.route("/login",methods=["GET","POST"])
def login():


    if request.method=="POST":


        email=request.form["email"]

        password=request.form["password"]



        response=users_table.scan()



        for user in response.get("Items",[]):


            if user["Email"]==email:


                if check_password_hash(
                    user["Password"],
                    password
                ):


                    session["user"]=user["FullName"]

                    session["email"]=user["Email"]


                    return redirect("/dashboard")


                else:

                    return "Invalid Password"



        return "Invalid Email"



    return render_template("login.html")




# ---------------- DASHBOARD ----------------


@app.route("/dashboard")
def dashboard():

    if "user" not in session:

        return redirect("/login")


    return render_template(
        "dashboard.html",
        username=session["user"]
    )



# ---------------- LOGOUT ----------------


@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")




# ---------------- ADD BUS ----------------


@app.route("/add-bus",methods=["GET","POST"])
def add_bus():


    if request.method=="POST":


        buses_table.put_item(

            Item={

                "BusId":str(uuid.uuid4()),

                "BusName":request.form["bus_name"],

                "Source":request.form["source"],

                "Destination":request.form["destination"],

                "DepartureTime":request.form["departure_time"],

                "TotalSeats":int(request.form["total_seats"]),

                "AvailableSeats":int(request.form["total_seats"]),

                "TicketPrice":int(request.form["ticket_price"])

            }

        )


        return "Bus Added Successfully!"



    return render_template("add_bus.html")




# ---------------- VIEW BUSES ----------------


@app.route("/buses")
def view_buses():

    response=buses_table.scan()

    buses=response.get("Items",[])


    return render_template(
        "buses.html",
        buses=buses
    )




# ---------------- OPEN BOOKING PAGE ----------------


@app.route("/book/<bus_id>")
def book_bus(bus_id):


    if "user" not in session:

        return redirect("/login")



    response=buses_table.get_item(

        Key={
            "BusId":bus_id
        }

    )


    if "Item" not in response:

        return "Bus not found"



    bus=response["Item"]



    return render_template(
        "booking.html",
        bus=bus
    )





# ---------------- CONFIRM BOOKING ----------------


@app.route("/confirm-booking/<bus_id>", methods=["POST"])
def confirm_booking(bus_id):

    if "user" not in session:
        return redirect("/login")


    travel_date = request.form["travel_date"]

    seats = int(request.form["seats"])


    response = buses_table.get_item(
        Key={
            "BusId": bus_id
        }
    )


    if "Item" not in response:
        return "Bus not found"


    bus = response["Item"]


    if bus["AvailableSeats"] < seats:
        return "Not enough seats available"



    total_price = seats * bus["TicketPrice"]


    # Create booking id once
    booking_id = str(uuid.uuid4())


    # Save booking

    bookings_table.put_item(

        Item={

            "BookingId": booking_id,

            "UserName": session["user"],

            "UserEmail": session["email"],

            "BusId": bus_id,

            "BusName": bus["BusName"],

            "Source": bus["Source"],

            "Destination": bus["Destination"],

            "DepartureTime": bus["DepartureTime"],

            "TravelDate": travel_date,

            "SeatsBooked": seats,

            "TotalPrice": total_price

        }

    )



    # Reduce seats

    buses_table.update_item(

        Key={
            "BusId": bus_id
        },

        UpdateExpression="SET AvailableSeats=:s",

        ExpressionAttributeValues={

            ":s": bus["AvailableSeats"] - seats

        }

    )


    return render_template(

        "booking_success.html",

        booking={

            "BookingId": booking_id,

            "BusName": bus["BusName"],

            "Source": bus["Source"],

            "Destination": bus["Destination"],

            "TravelDate": travel_date,

            "SeatsBooked": seats,

            "TotalPrice": total_price

        }

    )




# ---------------- MY BOOKINGS ----------------


@app.route("/my-bookings")
def my_bookings():


    if "user" not in session:

        return redirect("/login")



    response=bookings_table.scan()



    user_bookings=[]



    for booking in response.get("Items",[]):


        if booking["UserEmail"]==session["email"]:

            user_bookings.append(booking)



    return render_template(
        "my_bookings.html",
        bookings=user_bookings
    )





# ---------------- CANCEL BOOKING ----------------


@app.route("/cancel-booking/<booking_id>")
def cancel_booking(booking_id):


    response=bookings_table.get_item(

        Key={
            "BookingId":booking_id
        }

    )


    booking=response["Item"]



    bus_response=buses_table.get_item(

        Key={
            "BusId":booking["BusId"]
        }

    )


    bus=bus_response["Item"]



    buses_table.update_item(

        Key={
            "BusId":booking["BusId"]
        },


        UpdateExpression="SET AvailableSeats=:s",


        ExpressionAttributeValues={

            ":s": bus["AvailableSeats"] + int(booking.get("SeatsBooked", 1))

        }

    )



    bookings_table.delete_item(

        Key={
            "BookingId":booking_id
        }

    )


    return redirect("/my-bookings")

@app.route("/download-ticket/<booking_id>")
def download_ticket(booking_id):

    if "user" not in session:
        return redirect("/login")


    response = bookings_table.get_item(
        Key={
            "BookingId": booking_id
        }
    )


    if "Item" not in response:
        return "Booking not found"


    booking = response["Item"]


    file_path = "ticket.pdf"


    pdf = canvas.Canvas(
        file_path,
        pagesize=letter
    )


    width, height = letter


    # Title

    pdf.setFont(
        "Helvetica-Bold",
        22
    )


    pdf.drawCentredString(
        width/2,
        height-70,
        "BUS BOOKING TICKET"
    )


    pdf.setFont(
        "Helvetica-Bold",
        14
    )


    pdf.drawCentredString(
        width/2,
        height-100,
        "TICKET CONFIRMED"
    )


    # Outer box

    pdf.rect(
        50,
        100,
        width-100,
        height-230
    )



    pdf.setFont(
        "Helvetica-Bold",
        13
    )


    y = height - 150


    pdf.drawString(
        80,
        y,
        "BOOKING DETAILS"
    )


    y -= 25


    pdf.setFont(
        "Helvetica",
        12
    )


    details = [

        f"Booking ID : {booking['BookingId']}",

        "",

        "PASSENGER DETAILS",

        f"Name : {booking['UserName']}",

        f"Email : {booking['UserEmail']}",

        "",

        "TRAVEL DETAILS",

        f"Bus Name : {booking['BusName']}",

        f"Route : {booking['Source']} -> {booking['Destination']}",

        f"Travel Date : {booking['TravelDate']}",

        "",

        "PAYMENT DETAILS",

        f"Seats Booked : {booking['SeatsBooked']}",

        f"Total Amount : Rs. {booking['TotalPrice']}"

    ]



    for detail in details:

        pdf.drawString(
            80,
            y,
            detail
        )

        y -= 25



    pdf.line(
        80,
        y-10,
        width-80,
        y-10
    )


    pdf.setFont(
        "Helvetica-Bold",
        12
    )


    pdf.drawCentredString(
        width/2,
        y-45,
        "Thank You For Travelling With Us!"
    )


    pdf.save()


    return send_file(
        file_path,
        as_attachment=True
    )
    
@app.route("/admin-login", methods=["GET","POST"])
def admin_login():


    if request.method=="POST":

        email=request.form["email"]

        password=request.form["password"]


        response=admins_table.scan()


        for admin in response.get("Items",[]):


            if admin["Email"]==email and admin["Password"]==password:


                session["admin"]=email

                return redirect("/admin-dashboard")


        return "Invalid Admin Login"


    return render_template(
        "admin_login.html"
    )
    
@app.route("/admin-dashboard")
def admin_dashboard():


    if "admin" not in session:

        return redirect("/admin-login")


    return render_template(
        "admin_dashboard.html"
    )
    
@app.route("/admin-bookings")
def admin_bookings():


    if "admin" not in session:

        return redirect("/admin-login")


    response = bookings_table.scan()


    bookings = response.get(
        "Items",
        []
    )


    return render_template(
        "admin_bookings.html",
        bookings=bookings
    )
    
@app.route("/admin-users")
def admin_users():


    if "admin" not in session:

        return redirect("/admin-login")



    response = users_table.scan()



    users = response.get(
        "Items",
        []
    )



    return render_template(
        "admin_users.html",
        users=users
    )
    
@app.route("/admin-buses")
def admin_buses():


    if "admin" not in session:

        return redirect("/admin-login")


    response = buses_table.scan()


    buses = response.get(
        "Items",
        []
    )


    return render_template(
        "admin_buses.html",
        buses=buses
    )

if __name__=="__main__":

    app.run(debug=True)