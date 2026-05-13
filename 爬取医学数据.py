import requests
from lxml import etree
import pandas as pd
ls=[]
for j in range(6000,8100):
  try:
    headers = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
    "accept-language": "zh-CN,zh;q=0.9",
    "cache-control": "max-age=0",
    "^if-none-match": "W/^\\^e7a8-13AqICkWRWu+K8Ujq9LDK6VuF7I^^^",
    "^sec-ch-ua": "^\\^Google",
    "sec-ch-ua-mobile": "?0",
    "^sec-ch-ua-platform": "^\\^Windows^^^",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "same-origin",
    "sec-fetch-user": "?1",
    "upgrade-insecure-requests": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
}
    cookies = {
    "Hm_lvt_b1ccef85a3456b5f14347f4d25b82c86": "1713932822",
    "sl-session": "mvmUZunbKWYlq1sZuXDqhA==",
    "Hm_lpvt_b1ccef85a3456b5f14347f4d25b82c86": "1713933343"
}
    url = "https://www.dayi.org.cn/disease/115{}.html".format(j)
    print(url)
    response = requests.get(url, headers=headers, cookies=cookies)
    page = etree.HTML(response.text)
    name=page.xpath("//div[@class='el-card__body']/div/div[1]/h1/text()")[0]
    zzzs=page.xpath("//div[@id='symptomIntro']/following-sibling::div[1]/p/text()")[0]#症状总述
    yjjc=page.xpath('//div[@id="expectedInspection"]/following-sibling::div[1]/p/text()')[0]#预计检查
    zlyz=page.xpath("//div[@id='treatmentPrognosis']/following-sibling::div[1]/p/text()")[0]#治疗原则
    zdyz=page.xpath("//div[@id='diagnosisBasis']/following-sibling::div[1]/p/text()")[0]#诊断原则
    ysjy1=page.xpath("//div[@id='dietSuggestion']/following-sibling::div[1]//text()")#饮食建议
    ysjy=''
    for i in ysjy1:
       ysjy=ysjy+i
    dict={}
    dict['疾病']=name
    dict['症状总述']=zzzs
    dict['预计检查'] = yjjc
    dict['诊断原则']=zdyz
    dict['治疗原则']=zlyz
    dict['饮食建议']=ysjy.replace('\n','')
    ls.append(dict)
    print(dict)
    print(j)
  except:
    pass
df=pd.DataFrame(ls)
df.to_excel('C:/Users/zhangyang/Desktop/dayi1111.csv')


