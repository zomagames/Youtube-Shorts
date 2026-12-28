"""YouTube upload/delete through the YouTube Data API (OAuth refresh token)."""
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]


def _service():
    creds = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(path, title, description, tags):
    yt = _service()
    desc = (description.strip() + "\n\n#Shorts\nVisuals are AI-generated.").strip()
    body = {
        "snippet": {
            "title": title[:100],
            "description": desc[:4900],
            "tags": tags[:15],
            "categoryId": "27",  # Education
            "defaultLanguage": "en",
        },
        "status": {
            "privacyStatus": ("private" if os.environ.get("PUBLISH_AT") else (os.environ.get("YT_PRIVACY") or "public")),
            **({"publishAt": os.environ["PUBLISH_AT"]} if os.environ.get("PUBLISH_AT") else {}),
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True,  # AI-generated visuals disclosure
        },
    }
    media = MediaFileUpload(str(path), mimetype="video/mp4", resumable=True, chunksize=8 * 1024 * 1024)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def delete(video_id):
    _service().videos().delete(id=video_id).execute()


def stats(video_ids):
    """Views, likes and comments for the given video ids (YouTube Data API, same login as the uploads)."""
    yt = _service()
    out = {}
    for i in range(0, len(video_ids), 50):
        r = yt.videos().list(part="statistics,snippet,status", id=",".join(video_ids[i:i + 50])).execute()
        for v in r.get("items", []):
            st = v.get("statistics", {})
            out[v["id"]] = {"title": v["snippet"]["title"], "published": v["snippet"]["publishedAt"],
                            "privacy": v["status"]["privacyStatus"], "views": int(st.get("viewCount", 0)),
                            "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0))}
    return out


def branding(banner_path, description, keywords):
    """Sets the channel banner, description and keywords (YouTube does not allow name or avatar changes via the API)."""
    from googleapiclient.http import MediaFileUpload

    yt = _service()
    url = yt.channelBanners().insert(media_body=MediaFileUpload(banner_path, mimetype="image/png")).execute()["url"]
    ch = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    bs = ch["brandingSettings"]
    bs.setdefault("channel", {})
    bs["channel"]["description"] = description
    bs["channel"]["keywords"] = keywords
    bs.setdefault("image", {})["bannerExternalUrl"] = url
    yt.channels().update(part="brandingSettings", body={"id": ch["id"], "brandingSettings": bs}).execute()


def comments_to_answer(max_items=40):
    """Newest top-level comments on the channel's videos that nobody (including the owner) has answered yet."""
    yt = _service()
    ch = yt.channels().list(part="id", mine=True).execute()["items"][0]["id"]
    r = yt.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=ch, maxResults=max_items,
                                 order="time", textFormat="plainText").execute()
    out = []
    for it in r.get("items", []):
        sn = it["snippet"]; top = sn["topLevelComment"]["snippet"]
        if sn.get("totalReplyCount", 0) > 0:
            continue
        if (top.get("authorChannelId") or {}).get("value") == ch:
            continue
        out.append({"parent": sn["topLevelComment"]["id"], "text": top.get("textDisplay", ""), "author": top.get("authorDisplayName", ""),
                    "video": sn.get("videoId", "")})
    return out


def reply_comment(parent_id, text):
    _service().comments().insert(part="snippet", body={"snippet": {"parentId": parent_id, "textOriginal": text}}).execute()
