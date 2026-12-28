import logging
from app.services import news_feed, news_import
from app.schemas.news import SyncRequest
from app.config import get_settings
logging.basicConfig(level=logging.INFO)
items = [
 ("Synthetic test: Pakistan central bank keeps policy rate unchanged as inflation eases", "Synthetic test item written for a demo check, not real news. The State Bank said inflation in Pakistan eased and the rupee remained stable."),
 ("Synthetic test: Security Council meets on regional ceasefire proposal", "Synthetic test item, not real news. Delegates at the United Nations discussed a ceasefire proposal and humanitarian access."),
 ("Synthetic test: Glacier melt study warns of higher flood risk in northern valleys", "Synthetic test item, not real news. Researchers reported faster glacier melt and a rising risk of floods and climate stress."),
 ("Synthetic test: National assembly debates amendment to election law", "Synthetic test item, not real news. Lawmakers in parliament debated a constitutional amendment on the election commission."),
 ("Synthetic test: Local team wins friendly cricket match", "Synthetic test item, not real news. A friendly match ended in a narrow win."),
]
def rss():
    body = "".join(f"<item><title>{t}</title><link>https://example.test/{i}</link><description>{d}</description><pubDate>Sun, 27 Dec 2026 10:00:00 GMT</pubDate></item>" for i,(t,d) in enumerate(items))
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>Synthetic test feed</title>{body}</channel></rss>'.encode()
news_feed.fetch = lambda url: rss()
acc = news_import.queue(SyncRequest())
news_import.run_job(acc.job_id)
print(news_import.read_job(acc.job_id))
