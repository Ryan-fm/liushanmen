'use strict';
(async()=>{
 const id=k=>document.getElementById(k), s=await(await fetch('/api/auth/session')).json();
 if(s.authenticated){location.replace(returnPath());return}
 const setup=s.setup, title=setup?localText('创建工作台管理员','Set up workspace owner','管理者の初期設定','สร้างผู้ดูแลระบบ'):localText('登录工作台','Sign in to Flow','ワークスペースにログイン','เข้าสู่พื้นที่ทำงาน');
 id('title').textContent=id('submit').textContent=title;
 id('nameLabel').textContent=localText('用户名','Username','ユーザー名','ชื่อผู้ใช้');id('passLabel').textContent=localText('密码','Password','パスワード','รหัสผ่าน');
 id('codeField').hidden=!setup;id('code').required=setup;id('codeLabel').textContent=localText('本机一次性设置码','Local setup code','初期設定コード','รหัสตั้งค่าของเครื่อง');
 if(setup){id('hint').textContent=localText('从服务数据目录的 setup-code 文件读取设置码，并自设至少 12 位密码。','Read setup-code in the server data directory and choose a password of at least 12 characters.','サーバーの保存先にある setup-code を確認し、12文字以上のパスワードを設定してください。','อ่านไฟล์ setup-code ในโฟลเดอร์ข้อมูลของเซิร์ฟเวอร์ แล้วตั้งรหัสผ่านอย่างน้อย 12 ตัวอักษร');id('pass').minLength=12;id('pass').autocomplete='new-password'}
 id('submit').disabled=false;id('authForm').onsubmit=async e=>{e.preventDefault();id('submit').disabled=true;try{
 const r=await fetch('/api/auth/'+(setup?'setup':'login'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:id('name').value,password:id('pass').value,code:id('code').value})});
 if(r.ok){location.replace(returnPath());return}id('error').textContent=r.status===429?localText('尝试次数过多，五分钟后重试。','Try again in five minutes.','5分後に再度お試しください。','ลองใหม่ในอีก 5 นาที'):localText('请检查账号、密码或设置码。','Check your credentials or setup code.','入力した情報を確認してください。','ตรวจสอบชื่อผู้ใช้ รหัสผ่าน หรือรหัสตั้งค่า')
 }catch{id('error').textContent=localText('连接失败','Connection failed','接続エラー','เชื่อมต่อไม่สำเร็จ')}finally{id('submit').disabled=false}}
})()
