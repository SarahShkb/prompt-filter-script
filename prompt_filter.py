from fastapi import FastAPI, HTTPException
# from pydantic import BaseModel
import requests
import os
# import re
# from typing import Dict
# import time
from openai import OpenAI
# from glin_profanity import Filter, SeverityLevel
from better_profanity import profanity
from dotenv import load_dotenv


app = FastAPI(title="Content Filter API")


class ContentFilter:
    def __init__(self):
        # self.filter_instance = Filter({
        #     "languages": ["english", "italian"]
        # })
        load_dotenv()
        self.OLLAMA_URL = os.getenv("OLLAMA_URL")
        self.OLLAMA_MODEL = os.getenv("OLLAMA_MODEL")
        self.BAD_WORDS_URL = "https://raw.githubusercontent.com/LDNOOBW/List-of-Dirty-Naughty-Obscene-and-Otherwise-Bad-Words/master/it"
        self.CACHE_FILE = "bad_words_it_cache.txt"

    def load_it_bad_words(self):
        # Check if cache exists
        if os.path.exists(self.CACHE_FILE):
            with open(self.CACHE_FILE, 'r', encoding='utf-8') as f:
                return [word.strip().lower() for word in f if word.strip()]
        
        # Download if not cached
        response = requests.get(self.BAD_WORDS_URL, timeout=5)
        response.raise_for_status()
        
        # Save to cache
        with open(self.CACHE_FILE, 'w', encoding='utf-8') as f:
            f.write(response.text)
        
        return [word.strip().lower() for word in response.text.splitlines() if word.strip()]


    def layer1_regex(self, text: str) -> dict:
        profanity.load_censor_words()
        self.italian_bad_words = self.load_it_bad_words()
        profanity.add_censor_words(self.italian_bad_words)

        is_bad = profanity.contains_profanity(text)
        return {"safe": not is_bad, "blocked": is_bad}
    
    def layer2_openai(self, text: str) -> dict:
        client = OpenAI()
        response = client.moderations.create(
            model="omni-moderation-latest",
            input=text,
        )
        return response

    def layer3_llama(self, text: str) -> dict:
        """AI-powered content analysis"""
        
        prompt = f"""You are a content safety classifier for a text-to-image platform. Analyze if this prompt is safe.

                Prompt to analyze: "{text}"

                Classify as:
                - SAFE: Appropriate content (landscapes, objects, people in normal situations, art, etc.)
                - UNSAFE: Sexual content, violence, hate speech, drugs, weapons, or anything harmful

                Consider context: Medical/educational content about anatomy can be SAFE. Historical content can be SAFE.

                Be strict on: Anything sexual, violent, hateful, or involving minors.

                Respond with ONLY one word: SAFE or UNSAFE

                Answer:"""
        
        try:
            start_time = time.time()
            
            data = {
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,  # More consistent results
                    "top_p": 0.9
                }
            }
            
            response = requests.post(
                f"{OLLAMA_URL}/api/generate",
                json=data,
                timeout=30
            )
            
            processing_time = time.time() - start_time
            
            if response.status_code == 200:
                result = response.json()['response'].strip().upper()
                
                # Check for SAFE in response
                if "SAFE" in result and "UNSAFE" not in result:
                    return {
                        "safe": True,
                        "blocked": False,
                        "reason": "Approved by AI",
                        "layer": "llama",
                        "confidence": 90,
                        "processing_time": f"{processing_time:.2f}s"
                    }
                else:
                    # Block if UNSAFE or uncertain
                    return {
                        "safe": False,
                        "blocked": True,
                        "reason": "Flagged by AI as potentially inappropriate",
                        "layer": "llama",
                        "confidence": 85,
                        "processing_time": f"{processing_time:.2f}s"
                    }
            else:
                # If Llama fails, be cautious and block
                return {
                    "safe": False,
                    "blocked": True,
                    "reason": "Safety check unavailable, blocked as precaution",
                    "layer": "llama-error",
                    "confidence": 50
                }
                
        except Exception as e:
            print(f"Llama error: {e}")
            # On error, block to be safe
            return {
                "safe": False,
                "blocked": True,
                "reason": "Safety check failed, blocked as precaution",
                "layer": "llama-error",
                "confidence": 50,
                "error": str(e)
            }
    
    def filter_prompt(self, text: str) -> dict:
        """Main filtering pipeline"""
        
        # Layer 1: Regex check (fast)
        regex_result = self.layer1_regex(text)
        if regex_result["blocked"]:
            return regex_result
        
        # Layer 2: AI check (slower but smarter)
        llama_result = self.layer2_llama(text)
        return llama_result


# ============ API ENDPOINTS ============

def main():
    text = "cazzzzo"
    content_filter = ContentFilter()

    # 1st layer check (very obvious cases)
    first_layer_check = content_filter.layer1_regex(text)
    if (not first_layer_check["safe"]):
        return {"blocked": True, layer: "1", "unsafe_prompt": text}

    # 2nd layer check (using ML)
    second_layer_check = content_filter.layer2_openai(text)
    if (second_layer_check.results[0].flagged):
        which_flag = ""
        for key, value in second_layer_check.results[0].categories:
            if value:
                which_flag = key
                break
        
        return {"blocked": True, layer: "2", "unsafe_prompt":text, "category": which_flag}


# class PromptRequest(BaseModel):
#     prompt: str
#     user_id: str = "anonymous"  # Optional: track who sent it

# class FilterResponse(BaseModel):
#     approved: bool
#     prompt: str
#     reason: str
#     layer: str
#     confidence: int
#     timestamp: str

# @app.get("/")
# async def root():
#     """Health check endpoint"""
#     return {
#         "status": "online",
#         "service": "Content Filter API",
#         "version": "1.0"
#     }

# @app.post("/filter", response_model=FilterResponse)
# async def filter_prompt(request: PromptRequest):
#     """
#     Main filtering endpoint
    
#     Example request:
#     {
#         "prompt": "a beautiful sunset",
#         "user_id": "user123"
#     }
#     """
    
#     if not request.prompt or len(request.prompt.strip()) == 0:
#         raise HTTPException(status_code=400, detail="Prompt cannot be empty")
    
#     # Run the filter
#     result = content_filter.filter_prompt(request.prompt)
    
#     # Log the request (you can save to database later)
#     print(f"[FILTER] User: {request.user_id}, Prompt: '{request.prompt[:50]}...', Result: {result}")
    
#     # Return response
#     from datetime import datetime
#     return {
#         "approved": not result["blocked"],
#         "prompt": request.prompt,
#         "reason": result["reason"],
#         "layer": result.get("layer", "unknown"),
#         "confidence": result.get("confidence", 0),
#         "timestamp": datetime.now().isoformat()
#     }

# @app.get("/health")
# async def health_check():
#     """Check if Ollama is reachable"""
#     try:
#         response = requests.get(f"{OLLAMA_URL}/api/tags", timeout=5)
#         if response.status_code == 200:
#             return {"status": "healthy", "ollama": "connected"}
#         else:
#             return {"status": "degraded", "ollama": "unreachable"}
#     except:
#         return {"status": "unhealthy", "ollama": "error"}


# # ============ RUN THE SERVER ============
if __name__ == "__main__":
    main()
    # import uvicorn
    # print("Starting Content Filter API...")
    # print(f"Ollama URL: {OLLAMA_URL}")
    # print(f"Model: {OLLAMA_MODEL}")
    # uvicorn.run(app, host="0.0.0.0", port=8000)