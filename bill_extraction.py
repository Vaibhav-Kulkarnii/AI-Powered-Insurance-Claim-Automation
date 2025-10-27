from PyPDF2 import PdfReader
import yaml
import json
import os
import requests 

# Define the path to the configuration file (where the API key is stored)
# NOTE: We assume config.yaml is in the directory *above* BillExtraction,
# where main_BUPA.py is located.
CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.yaml")

# --- Configuration Loading ---
api_key = None
try:
    # Try to load from the config file in the parent directory
    with open(CONFIG_PATH) as file:
        data = yaml.load(file, Loader=yaml.FullLoader)
        api_key = data.get('GEMINI_API_KEY')
except FileNotFoundError:
    # Fallback if config.yaml is missing
    # We use a fallback key to ensure the flow continues for testing if environment variable is also missing
    api_key = os.environ.get('GEMINI_API_KEY', "YOUR_FALLBACK_KEY_HERE")
    print("Warning: config.yaml not found. Using environment variable or fallback key.")
except KeyError:
    # Fallback if the key is missing in the file
    api_key = os.environ.get('GEMINI_API_KEY', "YOUR_FALLBACK_KEY_HERE")
    print("Warning: 'GEMINI_API_KEY' not found in config.yaml. Using environment variable or fallback key.")


# --- PDF Processing (No Change) ---
def get_pdf_data(fpath):
    """
    Extracts text content from all pages of a PDF file.
    
    Args:
        fpath (str): The file path to the PDF.
        
    Returns:
        str: The concatenated text content of the entire PDF.
    """
    text = ""
    try:
        pdf = PdfReader(fpath)
        for page_num in range(len(pdf.pages)):
            page = pdf.pages[page_num]
            page_text = page.extract_text()
            if page_text:
                text += page_text + "\n"
        return text
    except Exception as e:
        print(f"Error reading PDF file {fpath}: {e}")
        return ""


# --- Information Extraction using LLM ---
def get_invoice_info_from_llm(data):
    """
    Uses the Gemini API to extract structured 'disease' and 'expense' data from raw invoice text.
    
    Args:
        data (str): The raw text extracted from the medical bill.
        
    Returns:
        dict: A dictionary in the format {'disease': str, 'expense': str}.
    """
    global api_key
    
    if not api_key or api_key == "YOUR_FALLBACK_KEY_HERE":
        print("Gemini API key is missing or invalid.")
        return {"disease": "API Key Error", "expense": "0"}

    # Define the Gemini API endpoint and model as per instructions
    GEMINI_MODEL = "gemini-2.5-flash-preview-09-2025"
    API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={api_key}"

    # Define the JSON schema for structured output
    response_schema = {
        "type": "OBJECT",
        "properties": {
            "disease": {"type": "STRING", "description": "The primary disease or condition treated, e.g., 'Fracture' or 'Consultation for cold'."},
            "expense": {"type": "STRING", "description": "The total expense amount from the bill as a string, including currency symbol if present, e.g., '$3150' or '3500 INR'."}
        },
        "required": ["disease", "expense"]
    }
    
    system_prompt = "Act as an expert in extracting information from medical invoices. You are given the invoice details of a patient. Go through the given document carefully and extract the 'disease' and the 'expense amount'. The output must strictly adhere to the provided JSON schema."
    user_query = f"INVOICE DETAILS:\n{data}"

    # Construct the payload
    payload = {
        "contents": [{"parts": [{"text": user_query}]}],
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": response_schema,
            "temperature": 0.0 # Set low for deterministic extraction
        }
    }

    try:
        # Send the POST request to the Gemini API
        headers = {'Content-Type': 'application/json'}
        response = requests.post(API_URL, headers=headers, json=payload)
        response.raise_for_status() # Raise HTTPError for bad responses (4xx or 5xx)
        
        result = response.json()
        
        # Extract the JSON string from the response
        response_text = result.get('candidates', [{}])[0].get('content', {}).get('parts', [{}])[0].get('text', '').strip()
        
        if not response_text:
            raise ValueError("LLM response content text is empty.")
            
        data = json.loads(response_text)

        # Basic validation to ensure the keys are present
        if 'disease' not in data or 'expense' not in data:
            print("Gemini response missing expected keys.")
            return {"disease": "Extraction Failure (Missing Keys)", "expense": "0"}
            
        return data
        
    except requests.exceptions.RequestException as e:
        print(f"API Request Error: {e}")
        return {"disease": "API Request Error", "expense": "0"}
    except (json.JSONDecodeError, ValueError) as e:
        print(f"Failed to parse JSON from LLM response or empty response: {e}")
        print(f"Raw LLM Output: {response_text if 'response_text' in locals() else 'N/A'}")
        return {"disease": "JSON Decode Error", "expense": "0"}
    except (KeyError, IndexError) as e:
        print(f"Unexpected response structure from Gemini API: {e}")
        return {"disease": "Response Structure Error", "expense": "0"}


if __name__ == '__main__':
    # Example usage for testing purposes (requires an actual PDF)
    bill_folder = "Bills"
    bill_name = "MedicalBill1.pdf"

    bill_path = os.path.join(bill_folder, bill_name)
    
    # Simple check for the required bill
    if not os.path.exists(bill_path):
        print(f"Test bill not found at {bill_path}. Cannot run extraction test.")
    else:
        print(f"Testing PDF extraction for {bill_name}...")
        bill_text = get_pdf_data(bill_path)
        print(f"--- Extracted Text Snippet ---\n{bill_text[:500]}...")
        
        print("\nTesting LLM info extraction...")
        invoice_info = get_invoice_info_from_llm(bill_text)
        print(f"--- Extracted Info ---\n{json.dumps(invoice_info, indent=4)}")
