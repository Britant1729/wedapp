from pydrive2.auth import GoogleAuth
from pydrive2.drive import GoogleDrive
import streamlit as st

# --- SERVICE ACCOUNT (NO BROWSER, NO LOGIN) ---
gauth = GoogleAuth()
gauth.settings['get_refresh_token'] = False  # Disable OAuth

# Load from secrets
service_account_info = dict(st.secrets["service_account"])
gauth.credentials = gauth._create_oauth2_credentials(service_account_info)

drive = GoogleDrive(gauth)
# ICE servers for WebRTC (for remote access)
RTC_CONFIGURATION = RTCConfiguration(
    {"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]}
)

# Get or generate session ID from query params
query_params = st.query_params
session_id = query_params.get("session", [None])[0]

if session_id is None:
    session_id = str(uuid.uuid4())
    st.query_params["session"] = session_id
    st.markdown(f"Share this custom link: {st.secrets['app_url']}?session={session_id}")  # Replace with your deployed URL
else:
    st.write(f"Session ID: {session_id}")

# Create or get Drive folder for session
def get_or_create_folder(folder_name):
    query = f"title='{folder_name}' and trashed=false and mimeType='application/vnd.google-apps.folder'"
    file_list = drive.ListFile({'q': query}).GetList()
    if file_list:
        return file_list[0]['id']
    else:
        folder = drive.CreateFile({'title': folder_name, 'mimeType': 'application/vnd.google-apps.folder'})
        folder.Upload()
        return folder['id']

folder_id = get_or_create_folder(f"session_{session_id}")

# Photo Capture
st.header("Capture Photo")
photo = st.camera_input("Take a photo")
if photo:
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    photo_name = f"photo_{timestamp}.jpg"
    with open(photo_name, "wb") as f:
        f.write(photo.getvalue())
    file_drive = drive.CreateFile({'title': photo_name, 'parents': [{'id': folder_id}]})
    file_drive.SetContentFile(photo_name)
    file_drive.Upload()
    os.remove(photo_name)
    st.success(f"Photo uploaded to session folder.")

# Video Recording
st.header("Record Video")
lock = threading.Lock()
video_container = {"video_path": None}

class VideoProcessor:
    def __init__(self):
        self.recording = False
        self.frames = []

    def recv(self, frame):
        img = frame.to_ndarray(format="bgr24")
        if self.recording:
            self.frames.append(img)
        return av.VideoFrame.from_ndarray(img, format="bgr24")

ctx = webrtc_streamer(
    key="video-recorder",
    mode=WebRtcMode.SENDRECV,
    rtc_configuration=RTC_CONFIGURATION,
    video_processor_factory=VideoProcessor,
)

if ctx.video_processor:
    if st.button("Start Recording"):
        ctx.video_processor.recording = True
        st.write("Recording started...")

    if st.button("Stop Recording"):
        ctx.video_processor.recording = False
        if ctx.video_processor.frames:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            video_name = f"video_{timestamp}.mp4"
            height, width, _ = ctx.video_processor.frames[0].shape
            fourcc = cv2.VideoWriter_fourcc(*"mp4v")
            out = cv2.VideoWriter(video_name, fourcc, 20.0, (width, height))
            for frame in ctx.video_processor.frames:
                out.write(frame)
            out.release()
            file_drive = drive.CreateFile({'title': video_name, 'parents': [{'id': folder_id}]})
            file_drive.SetContentFile(video_name)
            file_drive.Upload()
            os.remove(video_name)
            ctx.video_processor.frames = []
            st.success(f"Video uploaded to session folder.")

# Access Files
st.header("Access Your Files")
file_list = drive.ListFile({'q': f"'{folder_id}' in parents and trashed=false"}).GetList()
if file_list:
    for file in file_list:
        st.write(f"- {file['title']} [Download]({file['alternateLink']})")
else:
    st.write("No files in this session yet.")
