import uuid
import json

import streamlit as st
import uuid
import json
import numpy as np
from yaml import SafeLoader
import yaml
import streamlit_authenticator as stauth
from streamlit_authenticator.utilities.hasher import Hasher

from pages.helper import db_queries
from pages.helper.data_models import PublicSubmissions
from pages.helper.utils import image_obj_to_numpy, extract_face_mesh_landmarks
from pages.helper.streamlit_helpers import require_login

st.set_page_config("Mobile UI", initial_sidebar_state="expanded")

# Allow mobile sessions to access pages that are normally login-protected
st.session_state.setdefault("allow_public", True)

# --- Load auth config and render mobile sidebar auth UI ---
try:
    with open("login_config.yml") as f:
        auth_config = yaml.load(f, Loader=SafeLoader)
except FileNotFoundError:
    auth_config = None

if auth_config:
    authenticator = stauth.Authenticate(
        auth_config["credentials"],
        auth_config["cookie"]["name"],
        auth_config["cookie"]["key"],
        auth_config["cookie"]["expiry_days"],
    )

    # Render login widget in the sidebar for mobile users
    with st.sidebar:
        authenticator.login(location="sidebar")

        # Only show signup/forgot when not authenticated
        if not st.session_state.get("authentication_status"):
            with st.expander("New user? Sign up here!"):
                with st.form("mobile_signup_form"):
                    m_new_username = st.text_input("Username")
                    m_new_name = st.text_input("Full Name")
                    m_new_email = st.text_input("Email")
                    m_new_city = st.text_input("City")
                    m_new_area = st.text_input("Area")
                    m_new_role = st.text_input("Role", value="User")
                    m_new_password = st.text_input("Password", type="password")
                    m_confirm_password = st.text_input("Confirm Password", type="password")
                    m_submitted = st.form_submit_button("Sign Up")
                if m_submitted:
                    if not all([m_new_username, m_new_name, m_new_email, m_new_city, m_new_area, m_new_role, m_new_password, m_confirm_password]):
                        st.error("All fields are required.")
                    elif m_new_password != m_confirm_password:
                        st.error("Passwords do not match.")
                    elif m_new_username in auth_config["credentials"]["usernames"]:
                        st.error("Username already exists.")
                    else:
                        hashed_pw = Hasher.hash(m_new_password)
                        auth_config["credentials"]["usernames"][m_new_username] = {
                            "email": m_new_email,
                            "name": m_new_name,
                            "city": m_new_city,
                            "area": m_new_area,
                            "role": m_new_role,
                            "password": hashed_pw,
                        }
                        with open("login_config.yml", "w") as f:
                            yaml.dump(auth_config, f)
                        st.success("Signup successful! You can now log in from the sidebar.")

            with st.expander("Forgot password?"):
                with st.form("mobile_forgot_form"):
                    fp_user = st.text_input("Username", key="m_fp_user")
                    fp_email = st.text_input("Registered Email", key="m_fp_email")
                    fp_new_pw = st.text_input("New Password", type="password", key="m_fp_new_pw")
                    fp_conf_pw = st.text_input("Confirm New Password", type="password", key="m_fp_conf_pw")
                    fp_sub = st.form_submit_button("Reset Password")
                if fp_sub:
                    if not all([fp_user, fp_email, fp_new_pw, fp_conf_pw]):
                        st.error("All fields are required to reset password.")
                    elif fp_new_pw != fp_conf_pw:
                        st.error("Passwords do not match.")
                    elif fp_user not in auth_config.get("credentials", {}).get("usernames", {}):
                        st.error("Username not found.")
                    else:
                        entry = auth_config["credentials"]["usernames"][fp_user]
                        if entry.get("email", "").lower() != fp_email.lower():
                            st.error("Email does not match our records for this username.")
                        else:
                            try:
                                new_hashed = Hasher.hash(fp_new_pw)
                            except Exception:
                                new_hashed = stauth.Hasher([fp_new_pw]).generate()[0]
                            auth_config["credentials"]["usernames"][fp_user]["password"] = new_hashed
                            with open("login_config.yml", "w") as f:
                                yaml.dump(auth_config, f)
                            st.success("Password reset successful. Please log in with your new password.")

    # When authenticated in sidebar, set session state values similar to Home.py
    if st.session_state.get("authentication_status"):
        username = st.session_state.get("username")
        if username and auth_config:
            user_info = auth_config["credentials"]["usernames"].get(username)
            if user_info:
                st.session_state["login_status"] = True
                st.session_state["user"] = user_info.get("name")
else:
    st.info("Authentication config not found (login/signup unavailable).")

# Small hint for mobile users
st.info("Open the sidebar to sign in or sign up. If the sidebar is hidden on your device, use the 'Mobile sign in / sign up' section below.")


st.title("Make a submission")

# --- In-page fallback auth (for mobile browsers that hide the sidebar) ---
if auth_config:
    if not st.session_state.get("authentication_status"):
        st.subheader("Mobile sign in / sign up")
        cols = st.columns(2)
        with cols[0]:
            # Login form
            with st.form("mobile_inpage_login"):
                ip_user = st.text_input("Username", key="ip_user")
                ip_pw = st.text_input("Password", type="password", key="ip_pw")
                ip_submit = st.form_submit_button("Sign In")
            if ip_submit:
                try:
                    # Use authenticator to verify credentials
                    res = authenticator.login(username=ip_user, password=ip_pw)
                except Exception:
                    # Fallback: manually check hashed password
                    user_entry = auth_config["credentials"]["usernames"].get(ip_user)
                    if user_entry:
                        try:
                            hashed = user_entry["password"]
                            ok = Hasher.verify_password(ip_pw, hashed)
                        except Exception:
                            ok = False
                    else:
                        ok = False
                    if ok:
                        st.session_state["authentication_status"] = True
                        st.session_state["username"] = ip_user
                        st.session_state["login_status"] = True
                        st.session_state["user"] = user_entry.get("name") if user_entry else ip_user
                        st.success("Signed in")
                    else:
                        st.error("Invalid username or password")

        with cols[1]:
            # In-page signup
            with st.expander("New user? Sign up here!"):
                with st.form("mobile_ip_signup_form"):
                    m_new_username = st.text_input("Username", key="ip_new_username")
                    m_new_name = st.text_input("Full Name", key="ip_new_name")
                    m_new_email = st.text_input("Email", key="ip_new_email")
                    m_new_city = st.text_input("City", key="ip_new_city")
                    m_new_area = st.text_input("Area", key="ip_new_area")
                    m_new_role = st.text_input("Role", value="User", key="ip_new_role")
                    m_new_password = st.text_input("Password", type="password", key="ip_new_pw")
                    m_confirm_password = st.text_input("Confirm Password", type="password", key="ip_confirm_pw")
                    m_submitted = st.form_submit_button("Sign Up")
                if m_submitted:
                    if not all([m_new_username, m_new_name, m_new_email, m_new_city, m_new_area, m_new_role, m_new_password, m_confirm_password]):
                        st.error("All fields are required.")
                    elif m_new_password != m_confirm_password:
                        st.error("Passwords do not match.")
                    elif m_new_username in auth_config["credentials"]["usernames"]:
                        st.error("Username already exists.")
                    else:
                        hashed_pw = Hasher.hash(m_new_password)
                        auth_config["credentials"]["usernames"][m_new_username] = {
                            "email": m_new_email,
                            "name": m_new_name,
                            "city": m_new_city,
                            "area": m_new_area,
                            "role": m_new_role,
                            "password": hashed_pw,
                        }
                        with open("login_config.yml", "w") as f:
                            yaml.dump(auth_config, f)
                        st.success("Signup successful! You can now log in.")

            # In-page forgot password
            with st.expander("Forgot password?"):
                with st.form("mobile_ip_forgot_form"):
                    fp_user = st.text_input("Username", key="ip_fp_user")
                    fp_email = st.text_input("Registered Email", key="ip_fp_email")
                    fp_new_pw = st.text_input("New Password", type="password", key="ip_fp_new_pw")
                    fp_conf_pw = st.text_input("Confirm New Password", type="password", key="ip_fp_conf_pw")
                    fp_sub = st.form_submit_button("Reset Password")
                if fp_sub:
                    if not all([fp_user, fp_email, fp_new_pw, fp_conf_pw]):
                        st.error("All fields are required to reset password.")
                    elif fp_new_pw != fp_conf_pw:
                        st.error("Passwords do not match.")
                    elif fp_user not in auth_config.get("credentials", {}).get("usernames", {}):
                        st.error("Username not found.")
                    else:
                        entry = auth_config["credentials"]["usernames"][fp_user]
                        if entry.get("email", "").lower() != fp_email.lower():
                            st.error("Email does not match our records for this username.")
                        else:
                            try:
                                new_hashed = Hasher.hash(fp_new_pw)
                            except Exception:
                                new_hashed = stauth.Hasher([fp_new_pw]).generate()[0]
                            auth_config["credentials"]["usernames"][fp_user]["password"] = new_hashed
                            with open("login_config.yml", "w") as f:
                                yaml.dump(auth_config, f)
                            st.success("Password reset successful. Please log in with your new password.")


image_col, form_col = st.columns(2)
image_obj = None
save_flag = 0

with image_col:
    image_obj = st.file_uploader(
        "Image", type=["jpg", "jpeg", "png"], key="user_submission"
    )
    if image_obj:
        import uuid

        unique_id = str(uuid.uuid4())

        with st.spinner("Processing..."):
            uploaded_file_path = "./resources/" + str(unique_id) + ".jpg"
            with open(uploaded_file_path, "wb") as output_temporary_file:
                output_temporary_file.write(image_obj.read())

            st.image(image_obj, width=200)
            image_numpy = image_obj_to_numpy(image_obj)
            face_mesh = extract_face_mesh_landmarks(image_numpy)

if image_obj:
    with form_col.form(key="new_user_submission"):
        name = st.text_input("Your Name")
        mobile_number = st.text_input("Your Mobile Number")
        email = st.text_input("Your Email")
        address = st.text_input("Address/Location last seen")
        birth_marks = st.text_input("Birth Marks")

        submit_bt = st.form_submit_button("Submit")

        public_submission_details = PublicSubmissions(
            submitted_by=name,
            location=address,
            email=email,
            face_mesh=json.dumps(face_mesh),
            id=unique_id,
            mobile=mobile_number,
            birth_marks=birth_marks,
            status="NF",
        )

        if submit_bt:
            db_queries.new_public_case(public_submission_details)
            save_flag = 1

    if save_flag == 1:
        st.success("Successfully Submitted")
