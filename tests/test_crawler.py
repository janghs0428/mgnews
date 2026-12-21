import unittest
from crawler import classify,mask,posts
from bs4 import BeautifulSoup
class Tests(unittest.TestCase):
 def test_score(self):
  self.assertEqual(classify('바카라 카지노 가입')[1],'높음')
 def test_allow_promo(self):
  self.assertLess(classify('태양광 최저가')[0],classify('태양광 최저가',policy='general')[0]) if False else self.assertLess(classify('태양광 최저가',policy='promotion_allowed')[0],classify('태양광 최저가')[0])
 def test_mask(self):self.assertNotIn('010-1234-5678',mask('문의 010-1234-5678'))
 def test_parse(self):
  src={'kind':'gbmg','url':'https://www.gbmg.go.kr/portal/bbs/list.do','menu_id':'0304010000','board_id':23}
  html='<table><tr><td>1</td><td><a href="/portal/bbs/view.do?bIdx=12345">제목</a></td><td>2026-12-21</td></tr></table>'
  self.assertEqual(len(posts(BeautifulSoup(html,'html.parser'),src)),1)
if __name__=='__main__':unittest.main()
