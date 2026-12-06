
import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

if not api_key:
    print("ERROR: API key not found")
else:
    try:
        client = genai.Client(api_key=api_key)

        response = client.models.generate_content(
            model="gemini-3.8-flash",
            contents="Explain Python variables in 3 simple sentences."
        )

        print("GEMINI CONNECTION SUCCESSFUL!")
        print(response.text)

        client.close()

    except Exception as error:
        print("ERROR:", error)
