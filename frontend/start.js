const express = require("express");
const app = express();
const authServices = require("./services/authApi");
const tripServices = require("./services/tripApi");
const path = require("path");

app.set('view engine', 'ejs');
app.set('views', 'views');

app.use(express.json());
app.use(express.urlencoded({extended: true}));
app.use(express.static(path.join(__dirname, 'public')));

function toNumber(value) {
    const cleaned = String(value ?? "")
        .replace(/[^0-9.]/g, "")
        .trim();
    const parsed = Number(cleaned);
    return Number.isFinite(parsed) ? parsed : 0;
}

function formatCurrency(value) {
    return new Intl.NumberFormat("en-IN", {
        maximumFractionDigits: 0,
    }).format(value);
}

function buildTripStatus(index) {
    if (index === 0) {
        return { label: "Latest", className: "status-upcoming" };
    }
    if (index < 3) {
        return { label: "Recent", className: "status-planned" };
    }
    return { label: "Saved", className: "status-completed" };
}

function tripEmoji(type) {
    const map = {
        Adventure: "🏔",
        Leisure: "🏖",
        Culture: "🏛",
        Nature: "🌿",
        Business: "🏙",
        Couple: "💕",
        Family: "👨",
        Solo: "🎒",
        Friends: "🎉",
    };
    return map[String(type || "").trim()] || "✈";
}

async function renderHomePage(res, user) {
    const trips = await tripServices.listTrips(user._id);
    const totalTrips = trips.length;
    const totalBudget = trips.reduce((sum, trip) => sum + toNumber(trip.budget), 0);
    const totalDays = trips.reduce((sum, trip) => sum + toNumber(trip.days), 0);
    const uniqueDestinations = new Set(
        trips.map((trip) => String(trip.destination || "").trim().toLowerCase()).filter(Boolean)
    ).size;

    const recentTrips = trips.slice(0, 5).map((trip, index) => ({
        ...trip,
        icon: tripEmoji(trip.type),
        status: buildTripStatus(index),
    }));

    return res.render("home", {
        user,
        stats: {
            totalTrips,
            totalBudget: formatCurrency(totalBudget),
            totalDays,
            uniqueDestinations,
        },
        recentTrips,
    });
}

app.get("/", (req, res, next) => {
    res.sendFile(path.join(__dirname, 'public', 'index.html'));
});

app.get("/login", (req, res, next) => {
    res.render("login", {errors: []});
});

app.get("/signup", (req, res, next) => {
    res.render("signup", {errors: []});
});

app.post("/signup", async (req, res, next) => {
    const data = req.body;
    console.log("Data is", data);
    const result = await authServices.postsignup(data);
    if (result.status === false) {
        res.render("signup", {errors: ["Email already registered!"]})
    } else if(result.status === true) {
    res.render("login", {errors:[]});
    } else if(result.message === 'username already exists') {
        res.render("signup", {errors: ['Username already exists']});
    }
});

app.post("/login", async (req, res, next) => {
    const data = req.body;
    console.log("Login data is", data);
    const result = await authServices.postLogin(data);
    console.log("Logged in successfully", result.status);
    if (result.status === false ){
        res.render('login', {errors: ["User doesn't exists!"]});
    } else if(result.status === true ) {
        console.log("user loggedin is ", result.user)
        await renderHomePage(res, result.user);
    } else {
        res.render("login", {errors: ["Password Invalid"]});
    }
});

app.get("/logout", async (req, res, next) => {
    // try {
    //     await authServices.logout();
    // } catch (e) {
    //     console.error("Logout API failed:", e.message);
    // }
    console.log("Logout successfully")
    return res.redirect("/");
});

app.get("/forget", (req, res, next) => {
    res.sendFile(path.join(__dirname, 'public', 'forget.html'));
});

app.post("/forget", async (req, res, next) => {
    const data = req.body;
    const result = await authServices.email(data);
    res.render('otp', {userid:result.id});
});

app.post("/otp/:id", async (req, res, next) => {
    const id = req.params.id;
    const data = req.body;
    const result = await authServices.otp(data);
    if(result.status == true ){
        res.render('updatePass', {userid: id});
    } else {
        res.sendFile(path.join(__dirname, 'public', 'otpinvalid.html'));
    }
});

app.post("/resetpass/:id", async (req, res, next) => {
    const id = req.params.id;
    const data = req.body;
    const result = await authServices.update(id, data);
    res.render("login", {errors:[]});
});

app.post("/gettripinput", async (req, res, next) => {
    const data = req.body;
    const result = await tripServices.gettripinput(data);
    res.render("createtrip", {user: result.user});
});

app.post("/trip", async (req, res, next) => {
    const data = req.body;
    console.log("data of trip is", data);
    const result = await tripServices.trip(data);
    if (result && result.success) {
        return res.redirect(`/myplans/${encodeURIComponent(data.userid)}`);
    }
    return res.status(502).send(
        `We could not generate your plan. ${result?.error || "Unknown error"}`
    );
});

app.get("/myplans/:userid", async (req, res, next) => {
    try {
        const userid = req.params.userid;
        const trips = await tripServices.listTrips(userid);
        const result = await tripServices.gettripinput({ userid });
        if (!result || !result.user) {
            return res.status(404).send("User not found.");
        }
        res.render("myplans", {
            trips,
            userid,
            user: result.user,
        });
    } catch (e) {
        console.error(e);
        res.status(500).send("Could not load your trips.");
    }
});

app.get("/tripview/:tripId", async (req, res, next) => {
    const { userid } = req.query;
    if (!userid) {
        return res.status(400).send("Missing userid.");
    }
    const result = await tripServices.getTrip(req.params.tripId, userid);
    if (!result || !result.trip) {
        return res.status(404).send("Trip not found.");
    }
    res.render("tripdetail", { trip: result.trip, userid, user: result.user });
});

app.post("/tripdelete/:tripId", async (req, res, next) => {
    try {
        const { tripId } = req.params;
        const { userid } = req.body;

        if (!userid) {
            return res.status(400).send("Missing userid.");
        }

        const result = await tripServices.deleteTrip(tripId, userid);
        if (!result.ok || !result.success) {
            return res.status(502).send(
                `Could not delete trip. ${result.error || "Unknown error"}`
            );
        }

        return res.redirect(`/myplans/${encodeURIComponent(userid)}`);
    } catch (e) {
        console.error(e);
        return res.status(500).send("Could not delete trip.");
    }
});

app.get("/back/:id", async (req, res, next) => {
    try {
        const userid = req.params.id;
        console.log("user id for home navigation", userid);
        const result = await tripServices.getTripsAndUser(userid);
        if (!result || !result.user) {
            return res.status(404).send("User not found.");
        }
        return renderHomePage(res, result.user);
    } catch (e) {
        console.error(e);
        return res.status(500).send("Could not load home page.");
    }
});

app.get("/settings/:id", async (req, res, next) => {
    const userid = req.params.id;
    const result = await tripServices.settings(userid);
    res.render("setting", {user: result.user});
});

app.get("/packages/:id", async (req, res, next) => {
    const userid = req.params.id;
    const result = await tripServices.settings(userid);
    res.render("packages", {user: result.user});
});

const PORT = 9876;
app.listen(PORT, () => {
    console.log(`Server running on address http://localhost:${PORT}`);
});
