document.addEventListener("DOMContentLoaded", () => {

    const toastBox = document.getElementById("toastContainer");

    function toast(message, type = "success") {

        if (!toastBox) return;

        const item = document.createElement("div");

        item.className = `inventrax-toast toast-${type}`;

        item.innerHTML =
            `<div>
                <strong>${type === "success" ? "Success" : "Notice"}</strong>
                <div>${escapeHTML(message)}</div>
            </div>
            <button class="toast-close">&times;</button>`;

        toastBox.appendChild(item);

        item.querySelector(".toast-close").onclick = () => item.remove();

        setTimeout(() => item.remove(), 4000);
    }


    function escapeHTML(value) {

        return String(value ?? "")
            .replaceAll("&", "&amp;")
            .replaceAll("<", "&lt;")
            .replaceAll(">", "&gt;")
            .replaceAll('"', "&quot;")
            .replaceAll("'", "&#039;");
    }


    async function api(url, options = {}) {

        const response = await fetch(url, {
            headers: {
                "Content-Type": "application/json"
            },
            ...options
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(
                data.message || "Something went wrong."
            );
        }

        return data;
    }


    async function submitJSON(
        form,
        url,
        buildData,
        successMessage = "Saved successfully."
    ) {

        try {

            const result = await api(url, {
                method: "POST",
                body: JSON.stringify(buildData())
            });

            toast(result.message || successMessage);

            form.reset();

            const modal = form.closest(".modal");

            if (modal) {
                bootstrap.Modal.getInstance(modal)?.hide();
            }

            setTimeout(() => window.location.reload(), 500);

        } catch (error) {

            toast(error.message, "danger");
        }
    }


    /* LOGOUT */

    document
        .getElementById("logoutButton")
        ?.addEventListener("click", async () => {

            try {

                const result = await api(
                    "/api/logout",
                    { method: "POST" }
                );

                window.location.href = result.redirect;

            } catch (error) {

                toast(error.message, "danger");
            }
        });


    /* LOGIN */

    const loginForm = document.getElementById("loginForm");

    loginForm?.addEventListener("submit", async event => {

        event.preventDefault();

        const email =
            document.getElementById("loginEmail").value.trim();

        const password =
            document.getElementById("loginPassword").value;

        if (!email || !password) {
            return toast(
                "Please enter both fields.",
                "danger"
            );
        }

        try {

            const result = await api("/api/login", {
                method: "POST",
                body: JSON.stringify({
                    email,
                    password
                })
            });

            window.location.href = result.redirect;

        } catch (error) {

            toast(error.message, "danger");
        }
    });


    /* REGISTER */

    const registerForm =
        document.getElementById("registerForm");

    registerForm?.addEventListener("submit", async event => {

        event.preventDefault();

        const email =
            document.getElementById("registerEmail").value.trim();

        const password =
            document.getElementById("registerPassword").value;

        const confirm =
            document.getElementById("registerConfirm").value;

        if (password !== confirm) {
            return toast(
                "Passwords do not match.",
                "danger"
            );
        }

        try {

            const result = await api("/api/register", {
                method: "POST",
                body: JSON.stringify({
                    email,
                    password
                })
            });

            toast(
                result.message || "Registration successful."
            );

            setTimeout(
                () => window.location.href = "/login",
                800
            );

        } catch (error) {

            toast(error.message, "danger");
        }
    });


    /* CONTACT */

    const contactForm =
        document.getElementById("contactForm");

    contactForm?.addEventListener("submit", event => {

        event.preventDefault();

        submitJSON(
            contactForm,
            "/api/contact",
            () => ({
                name:
                    document.getElementById("contactName")
                    ?.value.trim(),

                email:
                    document.getElementById("contactEmail")
                    ?.value.trim(),

                message:
                    document.getElementById("contactMessage")
                    ?.value.trim()
            }),
            "Message sent successfully."
        );
    });


    /* PASSWORD TOGGLE */

    const password =
        document.getElementById("loginPassword");

    const toggle =
        document.getElementById("toggleLoginPassword");

    const icon =
        document.getElementById("loginPasswordIcon");

    toggle?.addEventListener("click", () => {

        const showing = password.type === "text";

        password.type =
            showing ? "password" : "text";

        icon.classList.toggle(
            "bi-eye",
            showing
        );

        icon.classList.toggle(
            "bi-eye-slash",
            !showing
        );

        toggle.setAttribute(
            "aria-label",
            showing ? "Show password" : "Hide password"
        );
    });


    /* STOCK */

    const stockForm =
        document.getElementById("stockForm");

    stockForm?.addEventListener("submit", event => {

        event.preventDefault();

        submitJSON(
            stockForm,
            "/api/stock",
            () => ({
                product_name:
                    document.getElementById("productName")
                    .value.trim(),

                category:
                    document.getElementById("productCategory")
                    .value.trim(),

                quantity:
                    document.getElementById("productQuantity")
                    .value,

                price:
                    document.getElementById("productPrice")
                    .value,

                minimum_stock:
                    document.getElementById("productMinimum")
                    .value
            })
        );
    });


    /* SUPPLIER */

    const supplierForm =
        document.getElementById("supplierForm");

    supplierForm?.addEventListener("submit", event => {

        event.preventDefault();

        submitJSON(
            supplierForm,
            "/api/suppliers",
            () => ({
                supplier_name:
                    document.getElementById("supplierName")
                    .value.trim(),

                contact_person:
                    document.getElementById("supplierContact")
                    .value.trim(),

                email:
                    document.getElementById("supplierEmail")
                    .value.trim(),

                phone:
                    document.getElementById("supplierPhone")
                    .value.trim(),

                address:
                    document.getElementById("supplierAddress")
                    .value.trim()
            })
        );
    });


    /* CALCULATE TOTAL */

    function calculate(quantityId, priceId, totalId) {

        const quantity =
            Number(
                document.getElementById(quantityId)?.value || 0
            );

        const price =
            Number(
                document.getElementById(priceId)?.value || 0
            );

        const total =
            document.getElementById(totalId);

        if (total) {
            total.value =
                (quantity * price).toFixed(2);
        }
    }


    ["purchaseQuantity", "purchasePrice"]
        .forEach(id => {

            document.getElementById(id)
                ?.addEventListener("input", () =>
                    calculate(
                        "purchaseQuantity",
                        "purchasePrice",
                        "purchaseTotal"
                    )
                );
        });


    ["salesQuantity", "salesPrice"]
        .forEach(id => {

            document.getElementById(id)
                ?.addEventListener("input", () =>
                    calculate(
                        "salesQuantity",
                        "salesPrice",
                        "salesTotal"
                    )
                );
        });


    /* NEW PURCHASE ORDER */

    const purchaseForm =
        document.getElementById("purchaseForm");

    purchaseForm?.addEventListener("submit", event => {

        event.preventDefault();

        submitJSON(
            purchaseForm,
            "/api/purchase-orders",
            () => ({
                supplier_name:
                    document.getElementById("purchaseSupplier")
                    .value.trim(),

                product_name:
                    document.getElementById("purchaseProduct")
                    .value.trim(),

                quantity:
                    document.getElementById("purchaseQuantity")
                    .value,

                unit_price:
                    document.getElementById("purchasePrice")
                    .value,

                status:
                    document.getElementById("purchaseStatus")
                    .value
            })
        );
    });


    /* UPDATE PENDING PURCHASE ORDER */

    const updateModal =
        document.getElementById("updatePurchaseModal");

    const updateForm =
        document.getElementById("updatePurchaseForm");


    document
        .querySelectorAll(".update-purchase-btn")
        .forEach(button => {

            button.addEventListener("click", () => {

                document.getElementById(
                    "updatePurchaseId"
                ).value = button.dataset.id;

                document.getElementById(
                    "updatePurchaseSupplier"
                ).value = button.dataset.supplier;

                document.getElementById(
                    "updatePurchaseProduct"
                ).value = button.dataset.product;

                document.getElementById(
                    "updatePurchaseQuantity"
                ).value = button.dataset.quantity;

                document.getElementById(
                    "updatePurchaseStatus"
                ).value = "Received";

                new bootstrap.Modal(updateModal).show();
            });
        });


    updateForm?.addEventListener("submit", event => {

        event.preventDefault();

        const orderId =
            document.getElementById(
                "updatePurchaseId"
            ).value;

        const status =
            document.getElementById(
                "updatePurchaseStatus"
            ).value;

        submitJSON(
            updateForm,
            `/api/purchase-orders/${orderId}`,
            () => ({
                status: status
            }),
            "Purchase order updated successfully."
        );
    });


    /* SALES */

    const salesForm =
        document.getElementById("salesForm");

    salesForm?.addEventListener("submit", event => {

        event.preventDefault();

        submitJSON(
            salesForm,
            "/api/sales",
            () => ({
                product_name:
                    document.getElementById("salesProduct")
                    .value.trim(),

                quantity:
                    document.getElementById("salesQuantity")
                    .value,

                unit_price:
                    document.getElementById("salesPrice")
                    .value
            })
        );
    });

});