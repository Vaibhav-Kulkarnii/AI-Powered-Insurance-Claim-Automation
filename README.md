Here’s a **professional, clean, and compact `README.md`** for your GitHub project —
perfect for showcasing **ClaimEase** with AWS EC2 + Gemini API setup 👇

---

# 🩺 ClaimEase – AI-Powered Insurance Claim Automation

## 🚀 Overview

**ClaimEase** is an AI-powered web application that automates the **insurance claim process** using **Gemini API** and **Flask**, deployed on **AWS EC2**.
It extracts key details from uploaded **medical bills (PDF)** such as patient info, claim type, facility, and expenses — generating a structured, ready-to-use claim summary.

---

## ⚙️ Features

* 🧠 **AI Document Extraction** – Uses Gemini API to analyze and extract medical bill data.
* ⚙️ **Flask Backend** – Manages form submission, file upload, and AI integration.
* 🌐 **Cloud Deployment** – Hosted on AWS EC2 for scalable, real-time access.
* 🔒 **Secure Processing** – User data handled safely and not stored permanently.
* 🧾 **Automated Summaries** – Instantly displays structured claim results.

---

## 🧰 Tech Stack

| Component      | Technology       |
| -------------- | ---------------- |
| **Backend**    | Python (Flask)   |
| **AI Engine**  | Gemini API       |
| **Frontend**   | HTML, CSS        |
| **PDF Parser** | PyPDF2           |
| **Hosting**    | AWS EC2 (Ubuntu) |
| **Templating** | Jinja2           |

---

## 🧾 How It Works

1. User fills claim details and uploads a **PDF medical bill**.
2. Backend extracts text using **PyPDF2**.
3. Text is sent to **Gemini AI**, which identifies key details (patient info, expense, claim reason).
4. Extracted data is returned as **JSON** and displayed neatly on the result page.

---

## 🌍 Deployment

Deployed on **AWS EC2** with **Gunicorn** and **Nginx** for a secure, production-ready environment.

---

## 📦 Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/insurance-claim-automation.git
cd insurance-claim-automation

# Install dependencies
pip install -r requirements.txt

# Run Flask app
python main_BUPA.py
```

---

## 💡 Future Enhancements

* Integration with live insurance APIs for auto-claim filing
* Email claim report generation
* Multi-language OCR support

---


