import requests

url = "https://beta.ourmanna.com/api/v1/get?format=json&order=daily"

headers = {"accept": "application/json"}

response = requests.get(url, headers=headers)

print(response.text)
