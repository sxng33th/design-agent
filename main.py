import os
import io
from dotenv import load_dotenv
from pathlib import Path
from notion_client import Client
from google import genai
from google.genai import types
from PIL import Image


print(f"DEBUG: Key found? {'Yes' if os.getenv('GEMINI_API_KEY') else 'No'}")
env_path = Path(__file__).parent / ".env"
load_dotenv(dotenv_path=env_path)

# DEBUG CHECK
print(f"DEBUG: Looking for .env at: {env_path}")
print(f"DEBUG: File exists there? {env_path.exists()}")
print(f"DEBUG: GEMINI_API_KEY found? {'Yes' if os.getenv('GEMINI_API_KEY') else 'No'}")

NOTION_TOKEN = os.getenv("NOTION_TOKEN")
DATABASE_ID = os.getenv("DATABASE_ID")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

STRATEGY_MODEL = "gemini-3-flash-preview"
IMAGE_MODEL = "gemini-3.1-flash-image-preview"

# --- 2. INITIALIZE CLIENTS ---
notion = Client(auth=NOTION_TOKEN)
client = genai.Client(api_key=GEMINI_KEY)

def get_notion_request():
    """The 'Robust 2026' Fetcher: Works with the new Data Source architecture."""
    try:
        print(f"🛰️  Connecting to Database: {DATABASE_ID[:8]}...")
        
        # 1. First, we get the 'Data Source ID' from the database container
        db_info = notion.databases.retrieve(database_id=DATABASE_ID)
        
        # In 2026, a database can have multiple sources. We'll take the first one.
        source_id = db_info["data_sources"][0]["id"]
        print(f"🔗 Linked to Data Source: {source_id[:8]}...")

        # 2. Now we query the actual rows (pages) using the Data Source ID
        response = notion.data_sources.query(
            data_source_id=source_id,
            filter={
                "property": "Status",
                "status": {
                    "equals": "Ready for Draft"
                }
            }
        )
        results = response.get("results")

    except Exception as e:
        print(f"❌ Connection Error: {e}")
        return None

    if not results:
        print("📭 No 'Ready for Draft' requests found. Check your Notion row status!")
        return None

# 3. Clean and return the top request
    page = results[0]
    props = page["properties"]
    
    # Helper to safely grab text from a Rich Text list
    def get_text(prop_name):
        text_list = props.get(prop_name, {}).get("rich_text", [])
        return text_list[0]["plain_text"] if text_list else ""

    # Helper to safely grab text from a Title list
    def get_title(prop_name):
        title_list = props.get(prop_name, {}).get("title", [])
        return title_list[0]["plain_text"] if title_list else "Untitled Event"

    return {
        "event_name": get_title("Event Name"),
        "country": get_text("Country"),
        "brief": get_text("Creative Brief") or "Standard brand style",
        "page_id": page["id"]
    }
    

def generate_design_concept(brief):
    """Gemini 3 Pro acts as the Creative Director to write an image prompt."""
    print(f"🧠 Gemini is analyzing the brief for: {brief['event_name']}...")
    
    # We tell Gemini to be a designer and leave 'Safe Zones' for text
    system_prompt = f"""
    You are a Senior Art Director. 
    Event: {brief['event_name']}
    Location: {brief['country']}
    Concept: {brief['brief']}
    
    TASK: Write a 1-sentence visual prompt for the background asset for the given event. 
    The image must be a background for a square flyer.
    CRITICAL: Keep the top 30% of the image very simple/empty for high text legibility.
    Style: {brief['country']} aesthetic, clean, minimal, monochrome.
    """

    # CALL 1: Get the Strategy
    strategy = client.models.generate_content(
        model=STRATEGY_MODEL,
        contents=system_prompt
    )
    visual_prompt = strategy.text
    print(f"🎨 Strategy: {visual_prompt}")

    # CALL 2: Generate the Actual Image (Nano Banana 2)
    print("🖌️  Generating high-res background...")
    response = client.models.generate_content(
        model=IMAGE_MODEL,
        contents=visual_prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(aspect_ratio="1:1")
        )
    )

    # Save the generated image
    for part in response.parts:
        if part.inline_data is not None:
            img = Image.open(io.BytesIO(part.inline_data.data))
            img.save("flyer_bg.png")
            print("✅ Background saved as 'flyer_bg.png'!")

# --- 3. RUN THE AGENT ---
if __name__ == "__main__":
    design_brief = get_notion_request()
    if design_brief:
        generate_design_concept(design_brief)