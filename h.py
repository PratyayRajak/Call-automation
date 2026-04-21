
import asyncio, httpx
from app.core.config import load_settings

async def test():
    s = load_settings()
    print('Voice ID:', s.eleven_voice_id)
    print('API Key starts with:', s.eleven_api_key[:8])
    
    async with httpx.AsyncClient() as client:
        r = await client.get(
            f'https://api.elevenlabs.io/v1/voices/{s.eleven_voice_id}',
            headers={'xi-api-key': s.eleven_api_key}
        )
        print('ElevenLabs response:', r.status_code)
        if r.status_code != 200:
            print('Error:', r.text)

asyncio.run(test())
