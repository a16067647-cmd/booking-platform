const tg = window.Telegram.WebApp;
    tg.ready(); tg.expand();
    if (tg.themeParams.bg_color) { tg.setHeaderColor(tg.themeParams.bg_color); tg.setBackgroundColor(tg.themeParams.bg_color); }
    const $ = id => document.getElementById(id);
    const params = new URLSearchParams(location.search);
    const deepToken = params.get('start') || '';
    let authToken = '', role = 'customer', specialist = null, selectedService = null, selectedSlot = null;
    let slotsCache = new Map();
    const shopEl = $('shop'), logoEl = $('logo'), servicesEl = $('services'), dateEl = $('date'), slotsEl = $('slots'), bookBtn = $('bookBtn');

    function localDateString(d = new Date()) {
      return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
    }
    function escapeHtml(value) {
      const el = document.createElement('span'); el.textContent = value == null ? '' : String(value); return el.innerHTML;
    }
    async function api(path, options = {}) {
      const headers = new Headers(options.headers || {});
      if (authToken) headers.set('Authorization', `Bearer ${authToken}`);
      if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
      return fetch(path, {...options, headers});
    }
    async function authenticate() {
      if (!tg.initData) throw new Error('Mini Appni Telegram ichidan oching.');
      const res = await fetch('/api/auth/telegram', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({initData:tg.initData})});
      if (!res.ok) throw new Error('Telegram autentifikatsiyasi muvaffaqiyatsiz. Qayta oching.');
      const data = await res.json(); authToken = data.token; role = data.role || 'customer';
      return data;
    }
    function setLoading(on) { slotsEl.classList.toggle('loading', on); }

    async function loadAdminDashboard() {
      $('adminPanel').style.display = 'block';
      $('servicesCard').style.display = 'none';
      $('galleryCard').style.display = 'none';
      $('myBookingsCard').style.display = 'none';
      $('date').closest('.card').style.display = 'none';
      $('note').closest('.card').style.display = 'none';
      $('tezBron').style.display = 'none';
      $('bookBtn').style.display = 'none';
      $('panelBtn').style.display = 'none';
      shopEl.textContent = 'Booking Platform';
      $('profession').textContent = 'Super-admin';
      const content = $('adminPanelContent');
      content.textContent = 'Arizalar yuklanmoqda...';
      try {
        const res = await api('/api/admin/specialists?status=pending');
        if (!res.ok) throw new Error('Admin ruxsati yo‘q yoki server xatosi');
        const data = await res.json();
        content.replaceChildren();
        const items = data.specialists || [];
        if (!items.length) { content.textContent = 'Tasdiqlash kutilayotgan arizalar yo‘q.'; return; }
        items.forEach(item => {
          const card = document.createElement('div');
          card.style.cssText = 'padding:12px 0;border-bottom:1px solid var(--border)';
          const title = document.createElement('strong'); title.textContent = item.shop_name || 'Nomsiz biznes';
          const details = document.createElement('div'); details.style.cssText = 'font-size:14px;color:var(--text-secondary);margin:6px 0';
          details.textContent = `${item.first_name || 'Foydalanuvchi'} · ${item.username ? '@'+item.username : 'username yo‘q'} · Telegram ID: ${item.telegram_id}${item.phone ? ' · '+item.phone : ''}${item.address ? ' · '+item.address : ''}`;
          const id = document.createElement('div'); id.style.cssText = 'font-size:11px;color:var(--text-secondary);word-break:break-all'; id.textContent = item.id;
          const approve = document.createElement('button'); approve.className = 'btn'; approve.textContent = 'Tasdiqlash'; approve.style.cssText = 'width:auto;padding:10px 14px;margin:8px 8px 0 0';
          const reject = document.createElement('button'); reject.className = 'btn'; reject.textContent = 'Rad etish'; reject.style.cssText = 'width:auto;padding:10px 14px;margin:8px 0 0;background:#64748b';
          async function decide(status, button) {
            button.disabled = true;
            const response = await api(`/api/admin/specialists/${item.id}/approval?status=${status}`, {method:'PATCH'});
            if (!response.ok) { button.disabled = false; tg.showAlert('Amal bajarilmadi. Qayta urinib ko‘ring.'); return; }
            await loadAdminDashboard();
          }
          approve.onclick = () => decide('approved', approve);
          reject.onclick = () => decide('rejected', reject);
          card.append(title, details, id, approve, reject);
          content.append(card);
        });
      } catch (error) { content.textContent = error.message || 'Arizalarni yuklab bo‘lmadi.'; }
    }

    async function load() {
      try {
        const auth = await authenticate();
        if (auth.role === 'admin') { await loadAdminDashboard(); return; }
        if (!deepToken) { shopEl.textContent = 'Havola noto‘g‘ri'; return; }
        const res = await fetch(`/api/specialist/${encodeURIComponent(deepToken)}`);
        if (!res.ok) throw new Error('Mutaxassis topilmadi');
        specialist = await res.json();
        shopEl.textContent = specialist.shop_name || 'Booking';
        logoEl.textContent = (specialist.shop_name || 'B').charAt(0).toUpperCase();
        servicesEl.replaceChildren();
        if (!specialist.services.length) servicesEl.textContent = 'Hozircha xizmatlar yo‘q';
        specialist.services.forEach(service => {
          const item = document.createElement('div'); item.className = 'service-item';
          const left = document.createElement('div');
          const name = document.createElement('div'); name.className='service-name'; name.textContent=service.name;
          const meta = document.createElement('div'); meta.className='service-meta'; meta.textContent=`${service.duration} daqiqa`;
          left.append(name, meta);
          const price = document.createElement('div'); price.className='price'; price.textContent=`${Math.round(service.price).toLocaleString()} so‘m`;
          item.append(left, price); item.onclick=()=>selectService(service,item); servicesEl.append(item);
        });
        const today = localDateString(); dateEl.value=today; dateEl.min=today;
        const configRes=await fetch('/api/config');const config=configRes.ok?await configRes.json():{max_booking_days:30};
        dateEl.max=localDateString(new Date(Date.now()+Number(config.max_booking_days||30)*86400000));
        $('panelBtn').style.display = auth.role === 'specialist' && auth.specialist_id === specialist.id ? 'block' : 'none';
        await Promise.all([loadGallery(), loadMyBookings()]);
      } catch (error) {
        shopEl.textContent = error.message || 'Ma’lumot topilmadi';
        bookBtn.disabled=true;
      }
    }

    async function loadGallery() {
      if (!specialist) return;
      try {
        const res=await fetch(`/api/specialist/gallery/${specialist.id}`); if(!res.ok) return;
        const data=await res.json(), gal=$('gallery'); gal.replaceChildren();
        if(!data.photos?.length){gal.textContent='Hali rasmlar yo‘q';return;}
        data.photos.forEach(photo=>{const img=document.createElement('img');img.src=photo.url;img.alt='Mutaxassis galereyasi';img.loading='lazy';img.style.cssText='width:80px;height:80px;object-fit:cover;border-radius:10px';gal.append(img);});
      } catch (_) {}
    }

    async function loadMyBookings() {
      const card=$('myBookingsCard'), target=$('myBookings'); card.style.display='block'; target.textContent='Yuklanmoqda...';
      try {
        const res=await api('/api/my-bookings'); if(!res.ok) throw new Error();
        const data=await res.json(); target.replaceChildren();
        if(!data.bookings?.length){target.textContent='Hozircha bronlaringiz yo‘q';return;}
        data.bookings.forEach(booking=>{
          const row=document.createElement('div'); row.style.cssText='padding:10px 0;border-bottom:1px solid var(--border)';
          const details=document.createElement('div'); details.textContent=`${booking.shop_name||'Mutaxassis'} · ${booking.service||'Xizmat'} · ${new Date(booking.start).toLocaleString()} · ${booking.status}`; row.append(details);
          if(['pending','accepted'].includes(booking.status) && new Date(booking.start)>new Date()){
            const cancel=document.createElement('button'); cancel.textContent='Bekor qilish'; cancel.style.cssText='margin-top:6px;padding:7px 10px;border:0;border-radius:8px;background:#fee2e2;color:#991b1b';
            cancel.onclick=async()=>{cancel.disabled=true;const r=await api(`/api/my-bookings/${booking.id}/cancel`,{method:'POST'});if(r.ok){slotsCache.clear();await loadMyBookings();await loadSlots();}else{cancel.disabled=false;tg.showAlert('Bekor qilib bo‘lmadi');}};
            row.append(cancel);
          }
          target.append(row);
        });
      } catch (_) { target.textContent='Bronlarni yuklab bo‘lmadi'; }
    }

    async function togglePanel() {
      if(role!=='specialist' || !specialist) return;
      const panel=$('specialistPanel');
      if(panel.style.display==='none'){
        panel.style.display='block'; $('panelContent').textContent='Yuklanmoqda...';
        try{
          const res=await api(`/api/specialist/dashboard/${specialist.id}`); if(!res.ok) throw new Error();
          const data=await res.json(), content=$('panelContent'); content.replaceChildren();
          const earnings=document.createElement('div');earnings.textContent=`Bugungi sof daromad: ${Math.round(data.today_earnings).toLocaleString()} so‘m`;
          const count=document.createElement('div');count.style.marginTop='8px';count.textContent=`Kutilayotgan: ${data.pending_count}`;content.append(earnings,count);
          data.pending.forEach(item=>{
            const row=document.createElement('div');row.style.cssText='padding:10px 0;border-bottom:1px solid var(--border)';
            const text=document.createElement('div');text.textContent=`${new Date(item.start).toLocaleString()} · ${item.note||'Izoh yo‘q'}`;row.append(text);
            ['accepted','declined'].forEach(status=>{const button=document.createElement('button');button.textContent=status==='accepted'?'Qabul qilish':'Rad etish';button.style.cssText='margin:6px 6px 0 0;padding:8px;border:0;border-radius:8px';button.onclick=async()=>{button.disabled=true;const r=await api(`/api/specialist/${specialist.id}/bookings/${item.id}/status?status=${status}`,{method:'POST'});if(r.ok)togglePanelReload();else{button.disabled=false;tg.showAlert('Amal bajarilmadi');}};row.append(button);});content.append(row);
          });
          if(!data.pending.length)content.append(document.createTextNode('Kutilayotgan bronlar yo‘q'));
          const upcomingTitle=document.createElement('h3');upcomingTitle.textContent='Tasdiqlangan uchrashuvlar';content.append(upcomingTitle);
          (data.upcoming||[]).forEach(item=>{const row=document.createElement('div');row.style.cssText='padding:10px 0;border-bottom:1px solid var(--border)';const label=document.createElement('div');label.textContent=`${new Date(item.start).toLocaleString()} · ${item.note||'Izoh yo‘q'}`;row.append(label);['completed','cancelled'].forEach(status=>{const button=document.createElement('button');button.textContent=status==='completed'?'Yakunlandi':'Bekor qilish';button.style.cssText='margin:6px 6px 0 0;padding:8px;border:0;border-radius:8px';button.onclick=async()=>{button.disabled=true;const r=await api(`/api/specialist/${specialist.id}/bookings/${item.id}/status?status=${status}`,{method:'POST'});if(r.ok)togglePanelReload();else{button.disabled=false;tg.showAlert('Amal bajarilmadi');}};row.append(button);});content.append(row);});
          if(!(data.upcoming||[]).length)content.append(document.createTextNode('Tasdiqlangan uchrashuvlar yo‘q'));
          const profileRes=await api(`/api/specialist/profile/${specialist.id}`);if(!profileRes.ok)throw new Error();const profile=await profileRes.json();
          const serviceTitle=document.createElement('h3');serviceTitle.textContent='Xizmatlar';content.append(serviceTitle);
          profile.services.forEach(service=>{
            const row=document.createElement('div');row.style.cssText='padding:8px 0;border-bottom:1px solid var(--border)';
            const label=document.createElement('span');label.textContent=`${service.name} · ${Math.round(service.price).toLocaleString()} so‘m · ${service.duration_minutes} daqiqa${service.is_active?'':' · faol emas'}`;row.append(label);
            if(service.is_active){const remove=document.createElement('button');remove.textContent='O‘chirish';remove.style.cssText='margin-left:8px;padding:6px;border:0;border-radius:7px';remove.onclick=async()=>{if(!confirm('Xizmatni o‘chirish?'))return;const r=await api(`/api/specialist/${specialist.id}/services/${service.id}`,{method:'DELETE'});if(r.ok)togglePanelReload();else tg.showAlert('Xizmat o‘chirilmadi');};row.append(remove);}content.append(row);
          });
          const addTitle=document.createElement('h4');addTitle.textContent='Yangi xizmat qo‘shish';content.append(addTitle);
          const nameInput=document.createElement('input');nameInput.placeholder='Xizmat nomi';nameInput.maxLength=128;nameInput.style.cssText='width:100%;padding:10px;margin:4px 0;border-radius:8px;border:1px solid var(--border)';
          const priceInput=document.createElement('input');priceInput.type='number';priceInput.min='0';priceInput.placeholder='Narxi (so‘m)';priceInput.style.cssText=nameInput.style.cssText;
          const durationInput=document.createElement('input');durationInput.type='number';durationInput.min='5';durationInput.max='720';durationInput.value='30';durationInput.placeholder='Daqiqa';durationInput.style.cssText=nameInput.style.cssText;
          const addButton=document.createElement('button');addButton.className='btn';addButton.textContent='Xizmatni saqlash';addButton.onclick=async()=>{addButton.disabled=true;const r=await api(`/api/specialist/${specialist.id}/services`,{method:'POST',body:JSON.stringify({name:nameInput.value.trim(),price:Number(priceInput.value),duration_minutes:Number(durationInput.value)})});if(r.ok)togglePanelReload();else{addButton.disabled=false;tg.showAlert('Xizmat ma’lumotlarini tekshiring');}};content.append(nameInput,priceInput,durationInput,addButton);
          const scheduleTitle=document.createElement('h3');scheduleTitle.textContent='Ish jadvali (JSON)';content.append(scheduleTitle);
          const scheduleInput=document.createElement('textarea');scheduleInput.rows=8;scheduleInput.value=JSON.stringify(profile.working_hours,null,2);scheduleInput.style.cssText='width:100%;padding:10px;border-radius:8px;border:1px solid var(--border);background:var(--bg-card);color:var(--text);font-family:monospace';content.append(scheduleInput);
          const saveSchedule=document.createElement('button');saveSchedule.className='btn';saveSchedule.textContent='Jadvalni saqlash';saveSchedule.onclick=async()=>{try{const hours=JSON.parse(scheduleInput.value);saveSchedule.disabled=true;const r=await api(`/api/specialist/${specialist.id}/schedule`,{method:'PUT',body:JSON.stringify({working_hours:hours})});if(r.ok){slotsCache.clear();tg.showAlert('Jadval saqlandi');togglePanelReload();}else throw new Error();}catch(_){saveSchedule.disabled=false;tg.showAlert('Jadval JSON formatida va ish vaqtlari to‘g‘ri bo‘lishi kerak');}};content.append(saveSchedule);
        }catch(_){$('panelContent').textContent='Panelni yuklab bo‘lmadi';}
      }else panel.style.display='none';
    }
    async function togglePanelReload(){ $('specialistPanel').style.display='none'; await togglePanel(); await loadMyBookings(); }
    async function downloadQR(){if(!specialist||role!=='specialist')return;try{const res=await api(`/api/specialist/qr/${specialist.id}`);if(!res.ok)throw new Error();const blob=await res.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='specialist-qr.png';a.click();URL.revokeObjectURL(url);}catch(_){tg.showAlert('QR kodni olishda xatolik');}}
    async function uploadPhoto(){
      const input=$('photoInput');if(!input.files[0]||!specialist||role!=='specialist')return;
      const form=new FormData();form.append('file',input.files[0]);
      const res=await api(`/api/specialist/gallery/upload/${specialist.id}`,{method:'POST',body:form});
      if(res.ok){tg.HapticFeedback.notificationOccurred('success');await loadGallery();input.value='';}else tg.showAlert('Rasm yuklanmadi');
    }
    async function selectService(service, element){selectedService=service;selectedSlot=null;bookBtn.disabled=true;document.querySelectorAll('.service-item').forEach(i=>i.style.opacity='.55');if(element)element.style.opacity='1';slotsCache.clear();await loadSlots();}
    async function loadSlots(){
      if(!specialist||!selectedService)return;const date=dateEl.value;if(!date)return;
      const key=`${date}_${selectedService.duration}`;if(slotsCache.has(key)){renderSlots(slotsCache.get(key));return;}
      setLoading(true);try{const res=await fetch(`/api/slots/${specialist.id}?date=${encodeURIComponent(date)}&duration=${selectedService.duration}`);if(!res.ok)throw new Error();const data=await res.json();slotsCache.set(key,data.slots||[]);renderSlots(data.slots||[]);}catch(_){slotsEl.textContent='Vaqtlarni yuklashda xatolik';}finally{setLoading(false);}
    }
    function renderSlots(slots){slotsEl.replaceChildren();if(!slots.length){slotsEl.textContent='Bu kunda bo‘sh vaqt yo‘q';return;}slots.forEach(time=>{const el=document.createElement('div');el.className='slot';el.textContent=time;el.onclick=()=>{document.querySelectorAll('.slot.selected').forEach(s=>s.classList.remove('selected'));el.classList.add('selected');selectedSlot=time;bookBtn.disabled=false;tg.HapticFeedback.selectionChanged();};slotsEl.append(el);});}
    dateEl.onchange=()=>{selectedSlot=null;bookBtn.disabled=true;loadSlots();};
    bookBtn.onclick=async()=>{
      if(!selectedService||!selectedSlot||!authToken)return;bookBtn.disabled=true;
      try{const res=await api('/api/book',{method:'POST',body:JSON.stringify({specialist_id:specialist.id,service_id:selectedService.id,start_time:`${dateEl.value}T${selectedSlot}:00`,note:$('note').value.trim()||null})});
        if(!res.ok){const data=await res.json().catch(()=>({}));throw new Error(data.detail||'Bron amalga oshmadi');}
        tg.HapticFeedback.notificationOccurred('success');slotsCache.clear();selectedSlot=null;await Promise.all([loadSlots(),loadMyBookings()]);tg.showAlert('So‘rov yuborildi! Mutaxassis tasdiqlashini kuting.');
      }catch(error){tg.HapticFeedback.notificationOccurred('error');tg.showAlert(error.message||'Xatolik yuz berdi. Qayta urinib ko‘ring.');bookBtn.disabled=!selectedSlot;}
    };
    $('panelBtn').addEventListener('click', togglePanel);
    $('downloadQRButton').addEventListener('click', downloadQR);
    $('uploadPhotoButton').addEventListener('click', uploadPhoto);
    $('tezBron')?.addEventListener('click', async () => {
      if (!specialist || !specialist.services?.length) {
        tg.showAlert('Hozircha xizmatlar mavjud emas');
        return;
      }
      dateEl.value = localDateString();
      slotsCache.clear();
      await selectService(specialist.services[0], servicesEl.querySelector('.service-item'));
      const first = slotsEl.querySelector('.slot');
      if (first) first.click();
      else tg.showAlert('Bugun bo‘sh vaqt topilmadi');
    });
    load();
