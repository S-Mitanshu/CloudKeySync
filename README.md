# CloudKeySync

SBIBD-based Secure Cloud Group Key Agreement System

This project is my Flask-based implementation of a group key agreement system using an SBIBD approach. The idea is simple: a group of users can register, take part in a key generation process, and then use one shared conference key to access the shared file system.

## What this project does

I built a small local demo where:

- the admin sets the group size,
- participants register themselves,
- the admin starts the protocol,
- a common key is generated for the group,
- each participant can log in using their token,
- and then they can upload or download files after entering the shared conference key.

## Why this is useful for cloud systems

This project is relevant to cloud-based applications because it addresses a very practical problem: secure group data sharing in cloud environments.

In real cloud systems, multiple users often need to access the same shared data safely. The main challenge is to make sure that only authorized users can access the shared content and that the group key is generated in a secure and efficient way. This project shows a lightweight approach to that problem by combining:

- group key agreement,
- shared access control,
- secure file handling,
- and a simple web-based interface for users.

That makes it useful for understanding how secure collaboration can be designed for cloud storage, shared documents, remote work platforms, and enterprise data sharing systems.

## Example flow

Here is the flow I used while testing it:

1. Start the app.
2. Open the admin page at /admin.
3. Select the number of participants you want to work with.
4. Start the setup process.
5. Open the register page in multiple tabs or incognito windows so several participants can register at the same time.
6. Once enough participants are registered, the admin starts the key generation process.
7. Each participant then logs in with their name and token.
8. When a user tries to upload or download a file, the app asks for the common conference key.
9. Once the correct key is entered, the file action is allowed.

## Important note

This project uses local memory only. That means:

- the data is stored while the app is running,
- once the app stops, the registered users, generated keys, and uploaded files are lost,
- so this is meant for local testing and demonstration, not for permanent storage.

## How to run it

### 1. Create a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Install requirements

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 3. Start the app

```powershell
python app.py
```

Then open:

```text
http://127.0.0.1:5000
```

## Working tips

- Use separate browser tabs or incognito windows for different participants so one login session does not interfere with another.
- If you want to test with multiple users, open the register/login pages in separate tabs.
- The app is meant for local use and demonstration.

## Project structure

```text
SBIBD_ALGO/
├── app.py
├── protocol.py
├── sbibd.py
├── requirements.txt
├── templates/
└── README.md
```

## Notes

This is a local demo implementation of the SBIBD-based key agreement idea. It is useful for understanding the workflow and testing the logic, but it is not a full production-grade secure system.
