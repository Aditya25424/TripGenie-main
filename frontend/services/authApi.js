exports.postsignup = async (data) => {
    const response = await fetch("https://tripgenie-backend-f3nw.onrender.com/api/signup", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    })

    const result = await response.json();
    return result;
}

exports.postLogin = async (data) => {
    const response = await fetch("https://tripgenie-backend-f3nw.onrender.com/api/login", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    })

    const result = await response.json();
    return result;
};

exports.logout = async () => {
    const response = await fetch("https://tripgenie-backend-f3nw.onrender.com/api/logout", {
        method: "GET"
    });

    const result = await response.json();
    return result;
}

exports.email = async (data) => {
    const response = await fetch("https://tripgenie-backend-f3nw.onrender.com/api/forget", {
        method: "POST",
        headers: {
            "Content-type": "application/json"
        },
        body: JSON.stringify(data)
    });

    const result = await response.json()
    return result;
};

exports.otp = async (data) => {
    const response = await fetch("https://tripgenie-backend-f3nw.onrender.com/api/otp", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    });

    const result = await response.json();
    return result;
};

exports.update = async (id, data) => {
    const response = await fetch(`https://tripgenie-backend-f3nw.onrender.com/api/newpass/${id}`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(data)
    });

    const result = await response.json();
    return result;
};