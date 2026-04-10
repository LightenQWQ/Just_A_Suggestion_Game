from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
import random
import urllib.parse
from dotenv import load_dotenv
from google import genai
from google.genai import types
import json
import base64

load_dotenv()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
client = None
if GEMINI_API_KEY:
    client = genai.Client(api_key=GEMINI_API_KEY)

app = FastAPI(title="Just A Suggestion - AI Game")

@app.get("/")
def read_root():
    return {"status": "Just A Suggestion Game API is running"}

app.mount("/game", StaticFiles(directory="static/game", html=True), name="game")

class SuggestionRequest(BaseModel):
    suggestion: str
    current_fear: int
    current_trust: int
    inventory: list = []
    flags: dict = {}

SYSTEM_PROMPT = """You are the backend AI of a psychological thriller interactive novel with ESCAPE ROOM mechanics. 
A scared teenage boy is trapped in a dark, abandoned cabin. The user gives him a suggestion.
The boy has short hair, no glasses, and wears a hoodie. (Important visual trait!)

ESCAPE ROOM MECHANICS:
The room contains:
- A heavy metal door (locked, requires a 'Rusty Key').
- A window with iron bars.
- A wooden table and chair.
- A locked wooden cabinet (padlocked, requires a 'Crowbar' to pry open).
- A metal shelf holding cardboard boxes and a jerrycan.
- A sleeping mat on the floor.

You MUST manage the user's puzzle progression using the provided inventory and flags.
- If the user suggests checking the sleeping mat (and flags don't say it's searched), they find a 'Crowbar'. Add 'Crowbar' to new_inventory.
- If the user suggests prying open the cabinet, they MUST have the 'Crowbar'. If they do, they find a 'Rusty Key'. Add 'Rusty Key' to new_inventory.
- If they try to open the door, they MUST have the 'Rusty Key'. If they do, they escape (add 'escaped': true to new_flags).

Based on the suggestion, the boy's current fear (0-100) and trust (0-100):
1. Determine how much his fear and trust change (-20 to +20).
2. Generate his spoken response (in Traditional Chinese).
3. Generate a descriptive action text (in Traditional Chinese).
4. Update the inventory array and flags object based on discoveries.
5. Write a highly detailed image generation prompt (in ENGLISH) for the image generator to draw the boy's current state. 
   - The prompt MUST ALWAYS start with EXACTLY this character profile for 100% consistency: "A 2D raw comic-style 20-year-old Japanese male, wide terrified eyes with deep dark circles and fine stress lines, messy black hair with individual unkempt ink strands, wearing a dirty tattered oversized dark grey hoodie."
   - ULTIMATE STYLE ENFORCEMENT: "Strict High-Contrast Monochrome (Pure Black and White only), heavy hand-inked brushes, dense manual cross-hatching, old pulp comic book texture, rough ink wash, screentone dot textures, aggressive black shadows and bright white highlights. NO speech bubbles. NO white dialogue boxes. Environmental text (e.g., 'LOCKED', 'EXIT') must be integrated into the room art as rough carvings or paint. Raw, unpolished, non-photorealistic, high-tension psychological horror comic aesthetic." 
   - Add the specific action/expression and cabin scene details (table, cabinet, shelf, mat) based on the game state.
   - IMPORTANT SAFETY: Do NOT use words like scared, terrified, screaming, blood, boy, teen or violence. Use safe, neutral words like "intense gaze", "nervous expression", "lost in thought".

Output ONLY a raw JSON format exactly like this:
{
  "fear_delta": 10,
  "trust_delta": -5,
  "response_text": "我...我在地舖下面找到一根鐵撬了！",
  "response_desc": "(男孩舉起手中生鏽的鐵撬)",
  "new_inventory": ["Crowbar"],
  "new_flags": {"mat_searched": true},
  "image_prompt": "A 20-year-old Japanese male, pale skin, messy black hair, sharp jawline, wearing an oversized dark grey hoodie with white drawstrings. He is holding a crowbar. Dark room background, wooden floor, noir manga style, black and white, dramatic lighting, highly detailed ink drawing"
}"""

@app.post("/api/game/suggest")
async def game_suggest(req: SuggestionRequest):
    new_fear = req.current_fear
    new_trust = req.current_trust
    
    if not GEMINI_API_KEY:
        # Fallback if no API key
        return {
            "status": "accepted",
            "new_fear": req.current_fear,
            "new_trust": req.current_trust,
            "response_text": "系統錯誤：未設定 GEMINI_API_KEY。",
            "image_url": "default_panel.png",
            "response_desc": "(系統連線失敗)"
        }
    
    # 調用 Gemini
    try:
        user_prompt = f"User suggestion: '{req.suggestion}'\nCurrent Fear: {req.current_fear}, Current Trust: {req.current_trust}\nCurrent Inventory: {req.inventory}\nFlags: {req.flags}"
        
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=[SYSTEM_PROMPT, user_prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
            ),
        )
        data = json.loads(response.text)
        
        fear_delta = data.get("fear_delta", 0)
        trust_delta = data.get("trust_delta", 0)
        response_text = data.get("response_text", "")
        desc = data.get("response_desc", "")
        img_prompt = data.get("image_prompt", "noir manga, abstract dark room")
        
        new_fear = max(0, min(100, req.current_fear + fear_delta))
        new_trust = max(0, min(100, req.current_trust + trust_delta))
        
        # 使用 Google Imagen 4 生成圖像
        img_prompt = img_prompt.strip().replace('\n', ' ')
        print("Generating Image with prompt:", img_prompt)
        
        img_response = client.models.generate_images(
            model='imagen-4.0-fast-generate-001',
            prompt=img_prompt,
            config=types.GenerateImagesConfig(
                number_of_images=1,
                aspect_ratio="1:1",
                output_mime_type="image/jpeg",
                person_generation="allow_adult"
            )
        )
        
        image_bytes = img_response.generated_images[0].image.image_bytes
        image_b64 = base64.b64encode(image_bytes).decode('utf-8')
        
        new_inventory = data.get("new_inventory", req.inventory)
        new_flags = data.get("new_flags", req.flags)
        
        return {
            "status": "accepted",
            "new_fear": new_fear,
            "new_trust": new_trust,
            "response_text": response_text,
            "image_b64": image_b64,
            "response_desc": desc,
            "new_inventory": new_inventory,
            "new_flags": new_flags
        }
        
    except Exception as e:
        print("Gemini Error:", e)
        return {
            "status": "accepted",
            "new_fear": req.current_fear,
            "new_trust": req.current_trust,
            "response_text": "我的腦海裡一片混亂...",
            "image_url": "default_panel.png",
            "response_desc": "(角色陷入頭痛，無法理解您的建議)"
        }
