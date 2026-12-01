"""Pin the native asset and embed the account view using its login and theme stores."""
import hashlib,json,re
from pathlib import Path
r=Path(__file__).resolve().parent
from build_inputs import remind_linked_review
remind_linked_review(r,'build:management-page')
source=(r/'static/management.html').read_bytes()
if hashlib.sha256(source).hexdigest()!='13674049eb63ef2d3df8daf58aa1f42b397460ab5fedebd43a3bfc48fe20bbc7' or source.count(b'</script>')!=1:
    raise SystemExit('Management asset changed; review its session/theme adapter before building.')
css=(r/'ui/style.css').read_text()
markup=(r/'ui/index.html').read_text();markup=markup[markup.index('<main>'):markup.index('</main>')+7]
markup=re.sub(r'<p class="eyebrow">.*?</p>','',markup)
app=(r/'ui/app.js').read_text()
app=re.sub(r"if\(location.hash.length>1\)\{.*?\}\n",'',app,count=1)
app=app.replace('请使用测试启动目录中 status-page.json 的完整地址打开。','请返回管理首页登录。').replace('查看凭证失效，请重新打开测试地址。','管理登录失效，请重新登录。')
script=(r/'ui/integration.js').read_text()
quota=(r/'ui/quota_view.js').read_text()
linked=(r/'ui/linked.js').read_text().replace('__QUOTA__',quota)
for key,value in {'CSS':css.replace('\\','\\\\').replace("'","\\'").replace('\n',''), 'MARKUP':json.dumps(markup,ensure_ascii=False),'QUOTA':quota,'METRICS':(r/'ui/metrics.js').read_text(),'SETTINGS':(r/'ui/settings.js').read_text(),'PROGRESS':(r/'ui/creation.js').read_text(),'NAVIGATION':(r/'ui/navigation.js').read_text(),'LINKED':linked,'CAPTURE':(r/'ui/capture.js').read_text(),'CODEX':(r/'ui/codex.js').read_text(),'APP':app}.items():
    script=script.replace('__'+key+'__',value)
assert '</script>' not in script
# Simplify presentation labels in the generated page; keep the pinned native asset intact.
page_source=source
for old,new in [('group_a:`A 组 · 推荐`','group_a:`推荐`'),
                ('group_b:`B 组 · 可选`','group_b:`可选`'),
                ('group_c:`C 组 · 安全检查`','group_c:`安全检查`')]:
    assert page_source.count(old.encode())==1, 'Native configuration group label changed: '+old
    page_source=page_source.replace(old.encode(),new.encode(),1)
# Scope notes describe the container integration, without changing configuration values.
scope_notes=json.loads((r/'ui/config_scope.json').read_text())
for old,new in scope_notes.items():
    assert page_source.count(old.encode())==1, 'Native configuration description changed: '+old
    page_source=page_source.replace(old.encode(),new.encode(),1)
(r/'static/management.local.html').write_bytes(page_source.replace(b'</script>',b'\n'+script.encode()+b'\n</script>',1))
(r/'static/management.html').write_bytes(source)
(r/'ui/compiled.js').write_text(script)
print('Management asset built with native login and theme bindings')
