# Import necessary libraries
import os, re
import json
from flask import Flask, render_template, request, redirect, url_for
from langchain_community.document_loaders import DirectoryLoader, PyPDFLoader
# --- SWITCHED TO GEMINI LANGCHAIN INTEGRATION ---
from langchain_google_genai import ChatGoogleGenerativeAI 
from langchain.prompts import PromptTemplate
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain.chains import LLMChain
from langchain.schema import Document

# Import functions from the separate bill_extraction module
try:
    from BillExtraction.bill_extraction import get_pdf_data, get_invoice_info_from_llm 
except ImportError:
    # Fallback/Error handling if bill_extraction is missing
    print("WARNING: bill_extraction module not found. The app will not run correctly.")
    def get_pdf_data(fpath): return "Error: bill_extraction missing."
    def get_invoice_info_from_llm(data): return {"disease": "Unknown", "expense": "0"}

# --- Configuration and Initialization ---

# Get the Gemini API key
# NOTE: Replace "YOUR KEY HERE" with your actual Gemini API key.
api_key = "AIzaSyDJrkABHZlCr0JfKxun1Z70N8vI9Ij2l5A" 

if api_key is None or api_key == "":
    print("Gemini API key not set or empty. Please set the environment variable.")
    # In a real app, you would exit or raise an error here.

# Initialize the Gemini API key environment variable for LangChain
os.environ['GEMINI_API_KEY'] = api_key 
FAISS_PATH = "faiss_index" # Path for vector store (not strictly used here but kept for context)

# Flask App
app = Flask(__name__)

# Paths for policy documents (Assuming these are local directories)
CLAIM_APPROVAL_DOCS = "./Policy_Documents/Claim_Approval/"
GENERAL_EXCLUSION_DOCS = "./Policy_Documents/General_Exclusion/"

# Global exclusion list for fast pre-check
general_exclusion_list = ["HIV/AIDS", "Parkinson's disease", "Alzheimer's disease", "pregnancy", "substance abuse", "self-inflicted injuries", "sexually transmitted diseases(std)", "pre-existing conditions"]

# --- LLM Context Loading Functions (Simulated Policy Loading) ---

def load_documents(directory):
    """
    Loads all PDF documents from a given directory.
    NOTE: In this canvas environment, this function might not find local files.
    """
    print(f"Attempting to load documents from: {directory}")
    
    try:
        # Load PDF files
        pdf_loader = DirectoryLoader(directory, glob="*.pdf", loader_cls=PyPDFLoader)
        docs = pdf_loader.load()
    except Exception as e:
        print(f"Error loading documents from {directory}: {e}")
        docs = []

    # If no documents are found, return a placeholder policy
    if not docs:
        print(f"No policy documents found in {directory}. Returning a dummy policy document.")
        return [Document(page_content="""
            Policy 101 - Claim Approval Context:
            - **Hospitalization:** Covered up to $10,000 per event. Must be medically necessary.
            - **Consultation:** Covered up to $500 per visit, maximum 10 visits per year.
            - **Pre-Authorization:** Required for all procedures over $5,000.
            
            Policy 101 - General Exclusion Context:
            - **Excluded Conditions:** All pre-existing conditions (e.g., Alzheimer's, Parkinson's), cosmetic surgery, and experimental treatments are explicitly excluded from coverage.
        """)]
    
    return docs

def get_claim_approval_context():
    """Returns the content of all Claim Approval documents as a single string."""
    docs = load_documents(CLAIM_APPROVAL_DOCS)
    # Simple concatenation of all page content for prompt insertion
    return "\n---\n".join([doc.page_content for doc in docs])

def get_general_exclusion_context():
    """Returns the content of all General Exclusion documents as a single string."""
    docs = load_documents(GENERAL_EXCLUSION_DOCS)
    return "\n---\n".join([doc.page_content for doc in docs])

# --- Prompt Templates ---

PROMPT = """
You are an expert insurance claim validator. Your task is to analyze a patient's claim against the provided policy documents and medical bill details.

Follow these steps:
1.  **Review the Claim Details:** Examine the Patient Info and Medical Bill Info.
2.  **Check Exclusion Policy:** Compare the Disease ({disease}) against the General Exclusion Context. If the disease or condition is explicitly listed (like pre-existing conditions), the claim must be rejected.
3.  **Check Approval Policy:** Analyze the claim against the Claim Approval Context. Look for coverage limits or specific requirements for the Claim Type (e.g., Hospitalization, Consultation).
4.  **Check Amount:** The extracted expense amount from the bill is ${bill_expense}. Compare this against any limits specified in the Claim Approval Context.

Based on your analysis, provide a detailed response that includes:
- **DECISION:** (APPROVED or REJECTED)
- **REASONING:** A concise explanation referencing the specific policy section (from the Claim Approval Context or General Exclusion Context) that supports your decision. If rejected, clearly state the exclusionary condition.

--- CONTEXT ---
Claim Approval Context: {claim_approval_context}
General Exclusion Context: {general_exclusion_context}

--- CLAIM DATA ---
Patient Info: {patient_info}
Medical Bill Info: {medical_bill_info}
Disease: {disease}
Bill Expense: {bill_expense}
"""

REJECTION_PROMPT = """
You are an expert insurance claim validator. The patient's disease '{disease}' is a **General Exclusion** under the insurance policy.

Your task is to immediately reject the claim based on this finding.

Provide a detailed response that only includes:
- **DECISION:** REJECTED
- **REASONING:** State clearly and formally that the claim is rejected because '{disease}' is on the General Exclusion List for non-covered or pre-existing conditions, referencing the policy.

--- CONTEXT ---
General Exclusion Context: {general_exclusion_context}

--- CLAIM DATA ---
Patient Info: {patient_info}
Medical Bill Info: {medical_bill_info}
"""

def check_claim_rejection(disease, general_exclusion_list, default_prompt):
    """
    Checks if the extracted disease is in the exclusion list and returns the appropriate prompt template string.
    """
    normalized_disease = disease.strip().lower()

    for excluded_condition in general_exclusion_list:
        if excluded_condition.lower() in normalized_disease or normalized_disease in excluded_condition.lower():
            return REJECTION_PROMPT
    
    return default_prompt


# --- Flask Routes ---

@app.route('/')
def index():
    """Renders the claim submission form (trial.html)."""
    # Assuming 'trial.html' is available in the templates directory
    return render_template('trial.html')

@app.route('/submit_claim', methods=['POST'])
def submit_claim():
    """Handles the claim submission, LLM processing, and result display."""
    
    # 1. Extract form data
    name = request.form.get('name', 'N/A')
    address = request.form.get('address', 'N/A')
    claim_type = request.form.get('claim_type', 'N/A')
    claim_reason = request.form.get('claim_reason', 'N/A')
    date = request.form.get('date', 'N/A')
    medical_facility = request.form.get('medical_facility', 'N/A')
    description = request.form.get('description', 'N/A')
    
    # Placeholder for the amount, which will be overwritten by the extracted bill amount
    extracted_amount = 0.00 

    # 2. Handle file upload (PDF)
    if 'file' not in request.files:
        output = "Error: No file was uploaded. Please upload a medical bill PDF."
        # Fallback render_template to show error
        return render_template("result.html", name=name, address=address, claim_type=claim_type, claim_reason=claim_reason, date=date, medical_facility=medical_facility, total_claim_amount="N/A", description=description, output=output)

    file = request.files['file']
    if file.filename == '':
        output = "Error: No file was selected. Please select a medical bill PDF."
        return render_template("result.html", name=name, address=address, claim_type=claim_type, claim_reason=claim_reason, date=date, medical_facility=medical_facility, total_claim_amount="N/A", description=description, output=output)

    if file:
        # Save file temporarily for processing
        temp_bill_path = os.path.join("/tmp", file.filename)
        
        # --- FIX: Ensure the directory exists before saving the file ---
        temp_dir = os.path.dirname(temp_bill_path)
        if temp_dir and not os.path.exists(temp_dir):
            try:
                os.makedirs(temp_dir, exist_ok=True)
            except OSError as e:
                # Handle case where directory creation fails (e.g., permission error)
                print(f"Error creating temporary directory {temp_dir}: {e}")
                output = f"Error creating temporary directory: {e}. Cannot save file."
                return render_template("result.html", name=name, address=address, claim_type=claim_type, claim_reason=claim_reason, date=date, medical_facility=medical_facility, total_claim_amount="N/A", description=description, output=output)

        file.save(temp_bill_path) # Save the uploaded file
        # --------------------------------------------------------------------------
        
        disease = "Unknown Condition"
        bill_expense = "N/A"

        try:
            # 3. Process the PDF bill
            bill_text = get_pdf_data(temp_bill_path)
            # 4. Extract structured info (disease, expense) using LLM (now Gemini in bill_extraction.py)
            bill_info = get_invoice_info_from_llm(bill_text)
            
            # Clean up the temporary file
            os.remove(temp_bill_path) # Restore cleanup
            
            # 5. Extract Expense and Disease from LLM output
            disease = bill_info.get("disease", "Unknown Condition")
            bill_expense = bill_info.get("expense", "0")
            
            # Sanitize and convert expense to float for calculations
            # Use regex to clean up currency symbols and commas, then convert to float
            extracted_amount = float(re.sub(r'[^\d.]', '', bill_expense) or 0)
            
        except Exception as e:
            print(f"Error during PDF processing or LLM extraction: {e}")
            output = f"Error processing file or extracting data: {e}. Ensure the PDF is clear and the Gemini API key is valid."
            # Fallback render_template to show error
            return render_template("result.html", name=name, address=address, claim_type=claim_type, claim_reason=claim_reason, date=date, medical_facility=medical_facility, total_claim_amount="N/A", description=description, output=output)


        if extracted_amount > 0:
            # 6. Prepare data for the main LLM analysis
            
            # Patient Info string for the prompt
            patient_info = f"Name: {name}, Address: {address}, Claim Type: {claim_type}, Reason: {claim_reason}, Date: {date}, Facility: {medical_facility}, Description: {description}"
            # Medical Bill Info string for the prompt (passing the full extracted text)
            medical_bill_info = f"Medical Bill Text Snippet: {bill_text[:500]}..." # Use a snippet to avoid huge token count
            
            # 7. Check for general exclusion and select the appropriate prompt
            validated_prompt_template = check_claim_rejection(disease, general_exclusion_list, PROMPT)
        
            # 8. Setup LangChain LLM Chain
            # Define all required input variables for the PromptTemplate
            prompt_variables = ["claim_approval_context", "general_exclusion_context", "patient_info", "medical_bill_info", "disease", "bill_expense"]
            
            # Create the PromptTemplate from the selected prompt string
            prompt_template = PromptTemplate(
                input_variables=prompt_variables,
                template=validated_prompt_template
            )

            # --- Use ChatGoogleGenerativeAI (Gemini) ---
            llm = ChatGoogleGenerativeAI(model="gemini-2.5-flash", 
                                         temperature=0.1, 
                                         google_api_key=api_key) 
            llmchain = LLMChain(llm=llm, prompt=prompt_template)
            
            # 9. Run the LLM chain with all inputs
            # Only include variables required by the selected prompt template
            input_data = {
                "claim_approval_context": get_claim_approval_context(),
                "general_exclusion_context": get_general_exclusion_context(),
                "patient_info": patient_info,
                "medical_bill_info": medical_bill_info,
                "disease": disease,
                "bill_expense": bill_expense
            }
            
            output = llmchain.run(input_data)
            
            # 10. Clean and render the result
            # Replace newlines with <br> for HTML rendering
            output = re.sub(r'\n', '<br>', output)
            
            return render_template("result.html", 
                                   name=name, 
                                   address=address, 
                                   claim_type=claim_type, 
                                   claim_reason=claim_reason, 
                                   date=date, 
                                   medical_facility=medical_facility, 
                                   total_claim_amount=f"{extracted_amount:.2f}", # Display formatted amount
                                   description=description, 
                                   output=output)
            
        else:
            # If no expense value has been extracted
            output = "Error: Could not extract a valid expense amount from the uploaded medical bill. Please upload a clear consultation receipt or bill."
            
            return render_template("result.html", 
                                   name=name, 
                                   address=address, 
                                   claim_type=claim_type, 
                                   claim_reason=claim_reason, 
                                   date=date, 
                                   medical_facility=medical_facility, 
                                   total_claim_amount="0.00", 
                                   description=description, 
                                   output=output)

# 11. Run the Flask application
if __name__ == '__main__':
    # Ensure policy directories exist for document loading functions
    os.makedirs(CLAIM_APPROVAL_DOCS, exist_ok=True)
    os.makedirs(GENERAL_EXCLUSION_DOCS, exist_ok=True)
    
    # --- Added explicit port 8081 for running the application ---
    app.run(host='0.0.0.0', port=5050, debug=True)

