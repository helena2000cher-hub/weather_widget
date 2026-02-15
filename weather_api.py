import requests

def get_weather(api_key, city, lang='ru'):
    """
    Fetches weather data from OpenWeatherMap.
    Returns a dictionary with weather details or None if failed.
    """
    if not api_key:
        print("API Key is missing.")
        return None

    url = "https://api.openweathermap.org/data/2.5/weather"
    params = {
        'q': city,
        'appid': api_key,
        'units': 'metric',
        'lang': lang
    }

    try:
        response = requests.get(url, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()

        # Extract relevant data
        temp = data['main']['temp']
        pressure_hpa = data['main']['pressure']
        pressure_mm = int(pressure_hpa * 0.75006) # Convert hPa to mmHg
        humidity = data['main']['humidity']
        wind_speed = data['wind']['speed']
        icon_code = data['weather'][0]['icon']
        description = data['weather'][0]['description']

        return {
            'temp': round(temp, 1),
            'pressure': pressure_mm,
            'humidity': humidity,
            'wind_speed': wind_speed,
            'icon': icon_code,
            'description': description
        }

    except requests.exceptions.RequestException as e:
        print(f"Error fetching weather: {e}")
        return None
