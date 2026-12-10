import os
import requests
from dotenv import load_dotenv
from google.transit import gtfs_realtime_pb2

load_dotenv()
app_id = os.environ["TRIMET_APP_ID"]

url = "https://developer.trimet.org/ws/V1/TripUpdate"
response = requests.get(url, params={"appID": app_id})
print("status:", response.status_code)

feed = gtfs_realtime_pb2.FeedMessage()
feed.ParseFromString(response.content)
print("header:")
print(feed.header)
print("number of entities:", len(feed.entity))
