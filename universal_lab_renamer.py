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
    
    # This prompt is generic enough for ANY Lab (Tensile, Hardness, etc.)
    prompt = f"""
    You are a Lab Data Assistant.
    
    --- INPUT ---
    Filename: "{filename}"
    Task: Identify the sample ID (number/letter) in the image and rename it based on the Master Key.
    
    --- RULES ---
    1. Look for handwritten numbers/labels on the object.
    2. Check the filename for prefixes (e.g., 'S_' for Steel) if the Key uses them.
    3. Detect the View/Angle (e.g., "Top_View", "Side_View", "Fracture_Surface") if visible.
    4. Match the identified ID to the Master Key below.
    
    --- MASTER KEY ---
    {key_content}
    ------------------

    Return JSON ONLY:
    {{
        "new_filename": "Material_Condition_Sample01_Side_View.jpg",
        "reasoning": "Found #1, Key maps Sample_01 to Steel/Heat."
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
    if not os.path.exists(KEY_PATH):
        print(f"❌ Error: 'key.txt' not found in {BASE_DIR}")
        return

    with open(KEY_PATH, 'r') as f:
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