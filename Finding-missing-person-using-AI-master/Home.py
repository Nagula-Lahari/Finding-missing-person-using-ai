import yaml
import base64
import streamlit as st
from yaml import SafeLoader
import streamlit_authenticator as stauth
from streamlit_authenticator.utilities.hasher import Hasher
from pages.helper import db_queries


def add_bg_from_local(image_file) :
    with open(image_file, "rb") as image_file:
        encoded_string = base64.b64encode(image_file.read())
    st.markdown(
        f"""
    <style>
    .stApp {{
        background-image: url(data:image/{"png"};base64,{encoded_string.decode()});
        background-size: cover;
    }}
    </style>
    """,
        unsafe_allow_html=True,
    )


if "login_status" not in st.session_state:
    st.session_state["login_status"] = False


# --- LOAD CONFIG FIRST ---
try:
    with open("login_config.yml") as file:
        config = yaml.load(file, Loader=SafeLoader)
except FileNotFoundError:
    st.error("Configuration file 'login_config.yml' not found")
    st.stop()

# --- LOGIN UI (show before signup) ---
authenticator = stauth.Authenticate(
    config["credentials"],
    config["cookie"]["name"],
    config["cookie"]["key"],
    config["cookie"]["expiry_days"],
)

# Render the login widget in the main area so users can sign in
authenticator.login(location="main")

# --- SIGNUP FORM (only show when NOT authenticated) ---
if not st.session_state.get("authentication_status"):
    with st.expander("New user? Sign up here!"):
        with st.form("signup_form"):
            new_username = st.text_input("Username")
            new_name = st.text_input("Full Name")
            new_email = st.text_input("Email")
            new_city = st.text_input("City")
            new_area = st.text_input("Area")
            new_role = st.text_input("Role", value="User")
            new_password = st.text_input("Password", type="password")
            confirm_password = st.text_input("Confirm Password", type="password")
            submitted = st.form_submit_button("Sign Up")
        if submitted:
            if not all([new_username, new_name, new_email, new_city, new_area, new_role, new_password, confirm_password]):
                st.error("All fields are required.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            elif new_username in config["credentials"]["usernames"]:
                st.error("Username already exists.")
            else:
                hashed_pw = Hasher.hash(new_password)
                config["credentials"]["usernames"][new_username] = {
                    "email": new_email,
                    "name": new_name,
                    "city": new_city,
                    "area": new_area,
                    "role": new_role,
                    "password": hashed_pw
                }
                # Save to YAML
                with open("login_config.yml", "w") as f:
                    yaml.dump(config, f)
                st.success("Signup successful! You can now log in.")

    # --- FORGOT PASSWORD ---
    with st.expander("Forgot password?"):
        with st.form("forgot_password_form"):
            fp_username = st.text_input("Username", key="fp_user")
            fp_email = st.text_input("Registered Email", key="fp_email")
            fp_new_password = st.text_input("New Password", type="password", key="fp_new_pw")
            fp_confirm_password = st.text_input("Confirm New Password", type="password", key="fp_conf_pw")
            fp_submitted = st.form_submit_button("Reset Password")

        if fp_submitted:
            if not all([fp_username, fp_email, fp_new_password, fp_confirm_password]):
                st.error("All fields are required to reset password.")
            elif fp_new_password != fp_confirm_password:
                st.error("Passwords do not match.")
            elif fp_username not in config.get("credentials", {}).get("usernames", {}):
                st.error("Username not found.")
            else:
                user_entry = config["credentials"]["usernames"][fp_username]
                registered_email = user_entry.get("email")
                if not registered_email or registered_email.lower() != fp_email.lower():
                    st.error("Email does not match our records for this username.")
                else:
                    # Hash and update password
                    try:
                        new_hashed = Hasher.hash(fp_new_password)
                    except Exception:
                        # Fallback to stauth Hasher generate if available
                        try:
                            new_hashed = stauth.Hasher([fp_new_password]).generate()[0]
                        except Exception as e:
                            st.error(f"Could not hash password: {e}")
                            new_hashed = None

                    if new_hashed:
                        config["credentials"]["usernames"][fp_username]["password"] = new_hashed
                        with open("login_config.yml", "w") as f:
                            yaml.dump(config, f)
                        st.success("Password reset successful. Please log in with your new password.")



# Access authentication status from session state
if st.session_state.get("authentication_status"):
    # Ensure username is present before indexing into config
    username = st.session_state.get("username")
    if not username:
        st.error("Login appears successful but username is missing from session. Please log in again.")
        # Clear any inconsistent login flags
        st.session_state["login_status"] = False
    else:
        authenticator.logout("Logout", "sidebar")

        st.session_state["login_status"] = True
        user_info = config["credentials"]["usernames"].get(username)
        if not user_info:
            st.error("Authenticated user not found in configuration. Contact admin.")
        else:
            st.session_state["user"] = user_info.get("name")

            st.write(
                f"<p style='color:grey; text-align:left; font-size:45px'>{user_info.get('name')}</p>",
                unsafe_allow_html=True,
            )

            st.write(
                f"<p style='color:grey; text-align:left; font-size:20px'>{user_info.get('area')}, {user_info.get('city')}</p>",
                unsafe_allow_html=True,
            )

            st.write(
                f"<p style='color:grey; text-align:left; font-size:20px'>{user_info.get('role')}</p>",
                unsafe_allow_html=True,
            )

            st.write("---")

            found_cases = db_queries.get_registered_cases_count(user_info.get("name"), "F")
            non_found_cases = db_queries.get_registered_cases_count(user_info.get("name"), "NF")

            found_col, not_found_col = st.columns(2)

            found_col.metric("Found Cases Count", value=len(found_cases))
            not_found_col.metric("Not Found Cases Count", value=len(non_found_cases))

elif st.session_state.get("authentication_status") == False:
    st.error("Username/password is incorrect")
elif st.session_state.get("authentication_status") == None:
    st.warning("Please enter your username and password")
    st.session_state["login_status"] = False
