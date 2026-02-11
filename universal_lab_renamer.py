import os
import glob
import json
import time
from google import genai
from google.genai import types

# --- 1. SETUP & CONFIGURATION ---
# Try to load .env, but don't crash if it's missing
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

API_KEY = os.environ.get("GEMINI_API_KEY")

# Look for files in the SAME folder as this script
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
KEY_PATH = os.path.join(BASE_DIR, "key.txt")
TEMPLATE_PATH = os.path.join(BASE_DIR, "key_template.txt")  # Fallback
MODEL_NAME = "models/gemini-2.0-flash"

if not API_KEY:
    print("❌ ERROR: Gemini API Key not found.")
    print("   Run: export GEMINI_API_KEY='your_key_here' in terminal")
    print("   OR create a .env file with GEMINI_API_KEY=your_key_here")
    exit()

client = genai.Client(api_key=API_KEY)

# --- 2. THE AI FUNCTION ---
def get_ai_renaming_suggestion(file_path, key_content):
    with open(file_path, "rb") as f:
        image_bytes = f.read()
    
    filename = os.path.basename(file_path)
    
    # Get creation date
    try:
        creation_time = os.path.getctime(file_path)
        date_str = time.strftime('%Y-%m-%d', time.localtime(creation_time))
    except Exception:
        date_str = time.strftime('%Y-%m-%d') # Fallback to today

    # This prompt is generic enough for ANY Lab (Tensile, Hardness, etc.)
    prompt = f"""
    You are a Lab Data Assistant.
    
    --- INPUT ---
    Filename: "{filename}"
    File Creation Date: "{date_str}"
    Task: Rename this file based on the Master Key and strict formatting rules.
    
    --- RULES ---
    1. **PRIORITY**: Check if the EXACT filename exists in the Master Key. If so, use the mapped value.
       - Example: "0 Aluminum A Scope.MP.jpg = 2026-02-11_Aluminum_Hardness_0C_Sample_A_Scope.jpg" -> New Name: "2026-02-11_Aluminum_Hardness_0C_Sample_A_Scope.jpg"
    
    2. **STRICT FORMAT**: All files MUST be renamed to:
       `YYYY-MM-DD_Material_Hardness_Condition_SampleID_View.jpg`
       
       - **YYYY-MM-DD**: Use "{date_str}" unless key specifies otherwise.
       - **Material**: Aluminum, Steel, Copper, CarbonFiber, CarbonRod, PVC, MicroscopySlide.
       - **Condition**: Map terms:
         - "Ice Water" -> "0C"
         - "Dry Ice" -> "-79C"
         - "Room Temp" -> "22C"
         - "400 Degrees" -> "400C"
         - If unknown -> "Condition"
       - **SampleID**: "Sample_A", "Sample_B", etc. If unknown -> "Sample_Unknown".
       - **View**: 
         - **Scope**: Microscope view (circular/texture).
         - **Machine**: Overview of the testing equipment.
         - **Machine_Reading**: Close-up of digital display/dial.
         - **Notecard**: White card with handwritten data.
       
       - Example: "Aluminum Ice Water A.MP.jpg" -> "{date_str}_Aluminum_Hardness_0C_Sample_A_Machine.jpg"
    
    3. **VISUAL ID**: If the filename is generic (e.g., "Scanned_..."), look at the image content.
       - **Notecard**: Look for white index cards with text.
       - **Machine_Reading**: Look for digital displays.
       - Identify material properties for other views.
    
    4. **Output Format**: Return JSON ONLY.
    
    --- MASTER KEY ---
    {key_content}
    ------------------

    Return JSON ONLY:
    {{
        "new_filename": "{date_str}_Steel_Hardness_22C_Sample_A_Notecard.jpg",
        "reasoning": "Direct map in key found." OR "Image shows a notecard for Sample A."
    }}
    """

    try:
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=[types.Content(role="user", parts=[
                types.Part.from_text(text=prompt),
                types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg")
            ])],
            config=types.GenerateContentConfig(response_mime_type="application/json")
        )
        return json.loads(response.text)
    except Exception as e:
        print(f"  ⚠️ API Error: {e}")
        return None

# --- 3. MAIN LOOP ---
def main():
    # Check for key.txt, fallback to key_template.txt
    final_key_path = KEY_PATH
    if not os.path.exists(KEY_PATH):
        if os.path.exists(TEMPLATE_PATH):
            print(f"⚠️ 'key.txt' not found, using 'key_template.txt' instead.")
            final_key_path = TEMPLATE_PATH
        else:
            print(f"❌ Error: Neither 'key.txt' nor 'key_template.txt' found in {BASE_DIR}")
            return

    with open(final_key_path, 'r') as f:
        key_content = f.read()

    # Scan for common image formats
    extensions = ['*.jpg', '*.jpeg', '*.png', '*.heic']
    files = []
    for ext in extensions:
        files.extend(glob.glob(os.path.join(BASE_DIR, ext)))
    
    print(f"🔍 Found {len(files)} images. Starting rename process...\n")

    for file_path in files:
        filename = os.path.basename(file_path)
        
        # Skip files that look like they are already renamed (contain underscores + material names)
        # Adjust this logic if your naming convention changes!
        if "Sample" in filename and ("View" in filename or "Test" in filename):
            continue

        print(f"Analyzing {filename}...")
        result = get_ai_renaming_suggestion(file_path, key_content)
        
        if result:
            new_name = result.get('new_filename')
            
            # Keep original extension
            ext = os.path.splitext(filename)[1]
            if not new_name.endswith(ext):
                new_name = os.path.splitext(new_name)[0] + ext

            if filename != new_name:
                print(f"  > Rename: {filename} -> {new_name}")
                try:
                    os.rename(file_path, os.path.join(BASE_DIR, new_name))
                    print("  ✅ Success.")
                except OSError as e:
                    print(f"  ❌ Rename Failed: {e}")
        
        time.sleep(1) # Avoid hitting rate limits

    print("\n🎉 Processing Complete!")

if __name__ == "__main__":
    main()