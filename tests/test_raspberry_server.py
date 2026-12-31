import json, os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import Mock, patch
from core.catalog import DB, Scryfall
from core.runtime import RASPBERRY_PI, STANDARD, data_dir
from webapp.server import create_app, credential
from server_admin import backup, restore, prune_preview

class RaspberryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.db=DB(self.root/'studio.sqlite3')
    def tearDown(self):
        self.temp.cleanup()
    def test_private_profile(self):
        host='https://mtg.example.ts.net'
        app=create_app(self.db,credential('a secure password'),auto_bracket=False,api=Mock(),secure=True,
            allowed_hosts=['mtg.example.ts.net','127.0.0.1'],profile=RASPBERRY_PI,
            allow_guests=False,allow_registration=False)
        self.addCleanup(app.extensions['studio_preview'].shutdown)
        with app.test_client() as c:
            def get(path):return c.get(path,base_url=host)
            def post(path,data):return c.post(path,base_url=host,json=data,headers={'X-MTG-Request':'1'})
            r=get('/api/session')
            self.assertEqual(r.json['profile'],'server-lite')
            self.assertFalse(r.json['guests']);self.assertFalse(r.json['registration'])
            self.assertEqual(get('/api/decks').status_code,401)
            self.assertEqual(post('/api/register',{'username':'visitor','password':'a secure password'}).status_code,403)
            r=post('/api/login',{'password':'a secure password'})
            self.assertEqual(r.status_code,200)
            for flag in ('Secure','HttpOnly','SameSite=Strict'):
                self.assertIn(flag,r.headers['Set-Cookie'])
            self.assertEqual(get('/api/decks').status_code,200)
            self.assertEqual(get('/api/server/status').status_code,200)
            self.assertEqual(post('/api/logout',{}).status_code,200)
            self.assertEqual(get('/api/decks').status_code,401)
            self.assertEqual(get('/healthz').status_code,200)
            self.assertEqual(c.get('/healthz',base_url='https://wrong.example').status_code,400)
    def test_stream_bulk(self):
        api=Scryfall()
        def card(pid,oid,price):
            return {'id':pid,'oracle_id':oid,'name':oid,'type_line':'Creature','prices':{'eur':price},'games':['paper']}
        prints=[card('p1','Alpha','0'),card('p2','Alpha','0.25'),card('p3','Alpha','2'),card('p4','Beta','1'),card('p5','Gamma','3')]
        oracle=[card('a','Alpha','2'),card('b','Beta','1'),card('c','Gamma','3')]
        meta={'data':[{'type':'oracle_cards','download_uri':'oracle','updated_at':'today'},
                      {'type':'default_cards','download_uri':'prints'}]}
        batches=[]
        upsert=self.db.upsert
        def write(cards):batches.append(len(cards));upsert(cards)
        with patch.object(api,'request',return_value=meta),patch.object(api,'_bulk_print_rows',side_effect=[iter(prints),iter(oracle)]),patch.object(self.db,'upsert',side_effect=write):
            self.assertEqual(api.bulk_into(self.db,lambda m:None,batch_size=2),(3,'today'))
        self.assertEqual(batches,[2,1])
        self.assertEqual(self.db.find('Alpha')['price_eur'],'0.25')
    def test_bulk_jsonl_gzip_and_legacy_both_paths(self):
        import gzip,io
        def card(pid,oid,price):
            return {"id":pid,"oracle_id":oid,"name":oid,"type_line":"Creature","prices":{"eur":price},"games":["paper"]}
        prints=[card("p1","Alpha","0"),card("p2","Alpha","0.20"),card("p3","Alpha","4"),card("p4","Beta","2")]
        oracle=[card("a","Alpha","4"),card("b","Beta","2")]
        for modern in (True,False):
            for streamed in (True,False):
                with self.subTest(modern=modern,streamed=streamed):
                    api=Scryfall();field="jsonl_download_uri" if modern else "download_uri"
                    urls={"oracle_cards":"https://bulk.example/oracle","default_cards":"https://bulk.example/prints"}
                    metadata={"data":[{"type":kind,field:url,"updated_at":"today"} for kind,url in urls.items()]}
                    if modern:
                        # Both keys advertised: prefer JSONL, not the legacy URL.
                        for m in metadata["data"]:m["download_uri"]="https://bulk.example/old"
                    def encode(rows):
                        if modern:return gzip.compress(("\n".join(json.dumps(r) for r in rows)+"\n").encode())
                        return json.dumps(rows).encode()
                    payload={urls["oracle_cards"]:encode(oracle),urls["default_cards"]:encode(prints)}
                    with patch.object(api,"request",return_value=metadata),patch("core.catalog.urllib.request.urlopen",side_effect=lambda req,**kw:io.BytesIO(payload[req.full_url])) as download:
                        if streamed:
                            self.assertEqual(api.bulk_into(self.db,lambda m:None,batch_size=1),(2,"today"))
                            self.assertEqual(self.db.find("Alpha")["price_eur"],"0.20")
                        else:
                            cards,date=api.bulk(lambda m:None)
                            self.assertEqual(date,"today")
                            self.assertEqual({c["name"]:c["price_eur"] for c in cards},{"Alpha":"0.20","Beta":"2"})
                        self.assertEqual(download.call_count,2)
    def test_bulk_compression_and_validation(self):
        import gzip,io
        from core.catalog import iter_bulk_rows
        api=Scryfall();data=b'{"id":"a"}\n\n{"id":"b"}\n'
        for raw in (data,gzip.compress(data),gzip.compress(b'[{"id":"a"},{"id":"b"}]')):
            with patch("core.catalog.urllib.request.urlopen",return_value=io.BytesIO(raw)):
                self.assertEqual(list(api._bulk_print_rows("https://bulk.example/cards")), [{"id":"a"},{"id":"b"}])
        with patch("core.catalog.urllib.request.urlopen",return_value=io.BytesIO(gzip.compress(data)[:-5])):
            with self.assertRaises((EOFError,OSError)):list(api._bulk_print_rows("https://bulk.example/cards"))
        with self.assertRaises(ValueError):list(iter_bulk_rows(io.StringIO('{"id":"a"}\nnull\n')))
        with self.assertRaises(RuntimeError):api._bulk_uri({"type":"oracle_cards"})
    def test_backup_restore(self):
        self.db.write('INSERT INTO decks(name,format) VALUES(?,?)',('Personal','Commander'))
        (self.root/'web_auth.json').write_text(json.dumps(credential('a secure password')))
        archive=backup(self.root)
        self.assertTrue(archive.exists())
        # Windows stat/chmod cannot represent POSIX owner-only mode bits.
        if os.name != 'nt':
            self.assertEqual(archive.stat().st_mode & 0o777,0o600)
        target=self.root/'restored'
        restore(target,archive,restore_auth=True)
        self.assertEqual(DB(target/'studio.sqlite3').rows('SELECT name FROM decks')[0]['name'],'Personal')
        self.assertTrue((target/'web_auth.json').exists())
        with self.assertRaises(FileExistsError):restore(target,archive)
    def test_cache_soft_quota(self):
        cache=self.root/'preview_cache';cache.mkdir()
        old=cache/'img_old.jpg';new=cache/'img_new.jpg';unrelated=cache/'other.jpg'
        for p in (old,new,unrelated):p.write_bytes(b'123')
        now=time.time();os.utime(old,(now-7200,now-7200))
        result=prune_preview(self.root,max_mb=0,now=now)
        self.assertEqual(result['removed'],1);self.assertFalse(old.exists())
        self.assertTrue(new.exists());self.assertTrue(unrelated.exists())
    def test_data_directory(self):
        with patch.dict(os.environ,{'MTG_DATA_DIR':str(self.root)}):self.assertEqual(data_dir(),self.root)
        self.assertLess(RASPBERRY_PI.threads,STANDARD.threads)
        self.assertGreater(RASPBERRY_PI.bulk_batch,0)
