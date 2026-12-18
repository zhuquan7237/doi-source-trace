import unittest
from decimal import Decimal
from doi_trace import clean_doi, classify, trace

DOI="10.3390/ma19184027"
class DOITraceTests(unittest.TestCase):
    def test_url(self):self.assertEqual(clean_doi("https://doi.org/10.3390/MA19184027"),DOI)
    def test_bad_doi(self):
        with self.assertRaises(ValueError):clean_doi("https://example.com/not-a-doi")
    def test_exact(self):self.assertEqual(classify({"doi":DOI},DOI,None),"exact_doi")
    def test_conflict(self):self.assertEqual(classify({"doi":DOI,"url":"https://doi.org/10.1234/other"},DOI,None),"different_or_conflicting_doi")
    def test_title_not_exact(self):self.assertEqual(classify({"title":"A b"},DOI,{"title":"A-B"}),"title_only_unverified")
    def test_quote_stops_search(self):
        def stub(url,*_):
            if "crossref" in url:return {"message":{"DOI":DOI,"title":["Sample"]}}
            self.assertTrue(url.endswith("/quote"))
            return {"usd":"0.03"}
        with self.assertRaises(RuntimeError):trace(DOI,"test-key",Decimal("0.02"),stub)
    def test_trace_exact(self):
        def stub(url,*_):
            if "crossref" in url:return {"message":{"DOI":DOI,"title":["Sample"]}}
            if url.endswith("/quote"):return {"usd":"0.005","covered":True}
            return {"results":[{"id":"opaque","doi":DOI}],"meta":{"charged_usd":"0.005"}}
        self.assertEqual(trace(DOI,"test-key",fetch=stub)["sproutsdata"]["status"],"verified_exact_doi")
if __name__=="__main__":unittest.main()
