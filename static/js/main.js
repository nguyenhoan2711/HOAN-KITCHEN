function initializePageControls(){
const serving=document.querySelector('#servings');
if(serving){
  // The database stores Decimal values; parse both invariant and Vietnamese-formatted numbers safely.
  const parseAmount=(value)=>{
    let raw=String(value??'').trim().replace(/[\s\u00a0\u202f]/g,'').replace(/[^\d,.-]/g,'');
    if(!raw)return NaN;
    const comma=raw.lastIndexOf(',');
    const dot=raw.lastIndexOf('.');
    if(comma>=0&&dot>=0){
      raw=comma>dot?raw.replace(/\./g,'').replace(',','.'):raw.replace(/,/g,'');
    }else if(comma>=0){
      raw=raw.replace(',','.');
    }
    const parsed=Number(raw);
    return Number.isFinite(parsed)?parsed:NaN;
  };
  const baseRaw=parseAmount(serving.dataset.original);
  const base=Number.isFinite(baseRaw)&&baseRaw>0?baseRaw:1;
  const cost=document.querySelector('#estimatedFoodCost');
  const pricedRows=Array.from(document.querySelectorAll('.ingredient-list li[data-price-total]'));
  const pricedCount=pricedRows.filter(row=>Number.isFinite(parseAmount(row.dataset.priceTotal))).length;
  const allCount=pricedRows.length;
  const format=n=>new Intl.NumberFormat('vi-VN',{maximumFractionDigits:2}).format(n);
  const updateServing=()=>{
    const count=parseAmount(serving.value);
    if(!Number.isInteger(count)||count<1||count>30)return;
    document.querySelectorAll('.amount').forEach(el=>{
      const original=parseAmount(el.dataset.amount);
      if(!Number.isFinite(original)){
        el.textContent='Chưa cập nhật';
        return;
      }
      const scaled=original*count/base;
      if(!Number.isFinite(scaled)){
        el.textContent='Chưa cập nhật';
        return;
      }
      el.textContent=format(Math.round((scaled+Number.EPSILON)*100)/100);
    });
    document.querySelectorAll('[data-nutrition][data-base]').forEach(el=>{const n=parseAmount(el.dataset.base);if(Number.isFinite(n))el.textContent=format(Math.round(n*count*10)/10);});
    if(cost){
      // Only price rows supported by recent FoodAPI VN observations; never substitute recipe budget.
      const amount=pricedRows.reduce((sum,row)=>{
        const lineCost=parseAmount(row.dataset.priceTotal);
        return Number.isFinite(lineCost)?sum+lineCost:sum;
      },0)*count/base;
      if(pricedCount===0){cost.textContent='Chưa có giá thị trường phù hợp';}
      else if(pricedCount<allCount){cost.textContent='Tạm tính '+new Intl.NumberFormat('vi-VN',{maximumFractionDigits:0}).format(Math.round(amount))+' ₫ ('+pricedCount+'/'+allCount+' nguyên liệu)';}
      else{cost.textContent=new Intl.NumberFormat('vi-VN',{maximumFractionDigits:0}).format(Math.round(amount))+' ₫';}
    }
  };
  serving.addEventListener('input',updateServing);
  serving.addEventListener('change',()=>{
    const count=parseAmount(serving.value);
    if(!Number.isInteger(count)||count<1)serving.value='1';
    else if(count>30)serving.value='30';
    updateServing();
  });
  updateServing();
}
const share=document.querySelector('#shareRecipe');if(share){share.addEventListener('click',async()=>{try{if(navigator.share)await navigator.share({title:document.title,url:location.href});else{await navigator.clipboard.writeText(location.href);share.textContent='Đã sao chép liên kết ✓'}
    if(share.dataset.trackUrl){const csrf=document.querySelector('[name=csrfmiddlewaretoken]')?.value||document.cookie.match(/(?:^|; )csrftoken=([^;]+)/)?.[1]||'';await fetch(share.dataset.trackUrl,{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':decodeURIComponent(csrf)}});}}catch(e){share.textContent='Không thể chia sẻ'}})}const form=document.querySelector('#chatForm');if(form){const area=document.querySelector('#chatMessages');if(area)area.scrollTop=area.scrollHeight;document.querySelectorAll('[data-chef-prompt]').forEach(chip=>chip.addEventListener('click',()=>{const field=form.querySelector('#question');field.value=chip.dataset.chefPrompt;field.focus();}));const clearBtn=document.querySelector('#clearChatHistory');if(clearBtn){clearBtn.addEventListener('click',async()=>{clearBtn.disabled=true;try{const csrf=form.querySelector('[name=csrfmiddlewaretoken]').value;const res=await fetch(clearBtn.dataset.clearUrl,{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':csrf}});if(res.ok&&area){area.replaceChildren();const welcome=document.createElement('div');welcome.className='bubble bot';welcome.textContent='Đã xóa lịch sử trò chuyện. Bạn cần gợi ý món hay tra cứu nguyên liệu nào?';area.appendChild(welcome);document.querySelector('#chatSources')?.replaceChildren();}}catch(_){}finally{clearBtn.disabled=false;}});}form.addEventListener('submit',async(e)=>{e.preventDefault();const input=document.querySelector('#question'),msg=input.value.trim(),button=form.querySelector('button');if(msg.length<2)return;const append=(txt,kind)=>{const node=document.createElement('div');node.className='bubble '+kind;node.textContent=txt;area.appendChild(node);area.scrollTop=area.scrollHeight};append(msg,'mine');input.value='';button.disabled=true;try{const data=new FormData();data.append('question',msg);const res=await fetch(form.action,{method:'POST',body:data,headers:{'X-CSRFToken':form.querySelector('[name=csrfmiddlewaretoken]').value}});const payload=await res.json();append(payload.answer||payload.error||'Có lỗi xảy ra.','bot');const links=document.querySelector('#chatSources');links.replaceChildren();for(const source of payload.sources||[]){const a=document.createElement('a');a.className='chat-source';a.href=source.url;a.textContent=source.title+' ↗';links.appendChild(a)}}catch(_){append('Không thể kết nối máy chủ lúc này. Vui lòng thử lại.','bot');}finally{button.disabled=false}})}const file=document.querySelector('#previewFile');if(file){file.addEventListener('change',()=>{const img=document.querySelector('#previewImage');if(file.files?.[0]){img.src=URL.createObjectURL(file.files[0]);img.classList.remove('d-none')}else img.classList.add('d-none')})}}

// Đổi giao diện bằng delegation, vẫn hoạt động khi menu được cập nhật bằng AJAX.
(function(){
  let theme=document.body.dataset.theme||'light';try{theme=localStorage.getItem('savora-theme')||theme;}catch(_){}
  document.body.dataset.theme=theme;
  function reflect(){const b=document.getElementById('themeToggle');if(b){b.textContent=document.body.dataset.theme==='dark'?'☀':'☾';b.setAttribute('aria-pressed',String(document.body.dataset.theme==='dark'));}}
  document.addEventListener('click',e=>{if(!e.target.closest('#themeToggle'))return;document.body.dataset.theme=document.body.dataset.theme==='dark'?'light':'dark';try{localStorage.setItem('savora-theme',document.body.dataset.theme);}catch(_){}reflect();});
  document.addEventListener('DOMContentLoaded',reflect);
  window.hkRefreshTheme=reflect;
})();

// Progressive enhancement: chỉ cập nhật vùng nội dung cần thay đổi.
(function(){
  let activeRequest=null;
  const prefetchCache=new Map();
  const sameOrigin=url=>url.origin===window.location.origin;
  const forbidden=url=>/\/django-admin\//.test(url.pathname);
  const isAjaxAllowed=(url)=>sameOrigin(url)&&!forbidden(url);
  const setBusy=(el,busy)=>{if(el)el.setAttribute('aria-busy',String(busy));};
  function restoreFilters(){
    const form=document.querySelector('#recipeFilterForm');if(!form)return;
    const params=new URLSearchParams(location.search);
    for(const el of form.elements){
      if(!el.name || !('value' in el))continue;
      el.value=params.get(el.name)||'';
    }
  }
  let regionRequest=null;
  async function loadRegion(url,target,loader,historyMode='push'){
    if(!target)return;
    if(regionRequest)regionRequest.abort();
    const controller=new AbortController();regionRequest=controller;
    const errorBox=document.querySelector('#recipeFilterError');
    errorBox?.classList.add('d-none');
    setBusy(target,true);if(loader)loader.classList.remove('d-none');
    if(target.id==='recipeResults'){target.replaceChildren();const status=document.createElement('p');status.setAttribute('role','status');status.textContent='Đang lọc món ăn phù hợp…';target.appendChild(status);}
    try{
      const res=await fetch(url,{signal:controller.signal,headers:{'X-Requested-With':'XMLHttpRequest'},credentials:'same-origin'});
      if(!res.ok)throw new Error('HTTP '+res.status);
      const html=await res.text();if(controller.signal.aborted)return;
      target.innerHTML=html;
      if(historyMode==='push')history.pushState({ajax:true},'',url);
      if(historyMode==='replace')history.replaceState({ajax:true},'',url);
      // Giữ nguyên trang, chỉ cuộn nhẹ về đầu danh sách sau khi đổi trang/lọc.
      if(target.id==='recipeResults'){
        const heading=document.querySelector('#recipeResults');
        heading?.scrollIntoView({behavior:'smooth',block:'start'});
      }
    }catch(error){
      if(error.name!=='AbortError'){
        if(target.id==='recipeResults')target.replaceChildren();
        if(errorBox)errorBox.classList.remove('d-none');
        else target.insertAdjacentHTML('afterbegin','<p class="alert alert-warning" role="alert">Không tải được dữ liệu. Vui lòng thử lại.</p>');
      }
    }finally{
      if(regionRequest===controller){setBusy(target,false);if(loader)loader.classList.add('d-none');regionRequest=null;}
    }
  }
  async function loadMain(url,options={}){
    if(activeRequest)activeRequest.abort();const controller=new AbortController();activeRequest=controller;
    const previousSidebarScroll=document.querySelector('.console-menu')?.scrollTop||0;
    const current=document.querySelector('main');setBusy(current,true);
    try{
      let html=null;
      let responseUrl=url;
      const cached=(!options.method||options.method.toUpperCase()==='GET')?prefetchCache.get(url):null;
      if(cached && Date.now()-cached.time<15000){html=cached.html;prefetchCache.delete(url);}
      else{
        const res=await fetch(url,{...options,signal:controller.signal,credentials:'same-origin',headers:{...(options.headers||{}),'X-Partial-Navigation':'1'}});
        if(!res.ok)throw new Error('HTTP '+res.status);
        responseUrl=res.url || url;
        html=await res.text();
      }
      if(controller.signal.aborted)return;
      const parsed=new DOMParser().parseFromString(html,'text/html');const next=parsed.querySelector('main');
      if(!next){window.location.assign(responseUrl);return;}
      current.replaceWith(next);
      const newMenu=document.querySelector('.console-menu');if(newMenu)newMenu.scrollTop=previousSidebarScroll;
      document.title=parsed.title||document.title;
      const alerts=parsed.querySelector('.notices');document.querySelector('.notices')?.remove();
      if(alerts)document.querySelector('main').before(alerts);
      const finalUrl=new URL(responseUrl,location.href);
      if(finalUrl.origin!==location.origin){location.assign(res.url);return;}
      if(options.historyMode!=='none')history.pushState({ajax:true},'',finalUrl.pathname+finalUrl.search);
      const nextNav=parsed.querySelector('#nav');const oldNav=document.querySelector('#nav');
      if(nextNav&&oldNav){oldNav.replaceWith(nextNav);window.hkRefreshTheme?.();}
      // Sidebar is inside main; page controls are reattached after each navigation.
      initializePageControls();initializeSpecialFilters();initQuickSuggestions();initDashboardMetrics();window.hkUpdateCommerce?.();document.dispatchEvent(new Event('hk:main-updated'));window.scrollTo({top:0,behavior:'instant'});
    }catch(e){if(e.name!=='AbortError'){
      console.error('Partial update failed:',e);
      const main=document.querySelector('main');
      if(main){
        let notice=document.getElementById('partialNavigationError');
        if(!notice){notice=document.createElement('div');notice.id='partialNavigationError';notice.className='container alert alert-warning mt-3';notice.setAttribute('role','alert');main.prepend(notice);}
        notice.textContent='Không thể tải phần nội dung mới. Bạn có thể thử lại bằng liên kết này: ';
        const retry=document.createElement('a');retry.href=url;retry.textContent='Tải trang';notice.appendChild(retry);
      }
    }}
    finally{if(activeRequest===controller)setBusy(document.querySelector('main'),false);}
  }

  let suggestionController=null;
  function initQuickSuggestions(){
    const input=document.querySelector('#recipeFilterForm input[name="q"]');
    if(!input||input.dataset.suggestReady)return;
    input.dataset.suggestReady='1';
    const datalist=document.getElementById('recipeQuickSuggestions');
    if(!datalist)return;
    let timer;
    input.addEventListener('input',()=>{
      clearTimeout(timer);
      if(suggestionController)suggestionController.abort();
      datalist.replaceChildren();
      if(!input.value.trim())return;
      timer=setTimeout(async()=>{
        const controller=new AbortController();suggestionController=controller;
        try{
          const url='/cong-thuc/goi-y/?q='+encodeURIComponent(input.value.trim());
          const response=await fetch(url,{signal:controller.signal,credentials:'same-origin'});
          if(!response.ok)return;
          const data=await response.json();
          if(controller.signal.aborted)return;
          for(const item of data.results){const option=document.createElement('option');option.value=item.title;datalist.append(option);}
          const status=document.getElementById('recipeSuggestStatus');
          if(status)status.textContent=data.results.length?'Có '+data.results.length+' món gợi ý; chọn tên món rồi nhấn Áp dụng bộ lọc.':'';
        }catch(error){if(error.name!=='AbortError')console.warn(error);}
      },250);
    });
  }


  let dashboardChart=null;
  function initDashboardMetrics(){
    const sel=document.querySelector('#metric-period'),summary=document.querySelector('#metric-summary');
    const canvas=document.querySelector('#favorite-chart'),top=document.querySelector('#metric-top');
    if(!sel||!summary||!canvas||!top||sel.dataset.metricsBound)return;
    sel.dataset.metricsBound='1';
    async function refresh(){
      summary.textContent='Đang tải thống kê…';
      try{const response=await fetch('/quan-tri/so-lieu/?period='+encodeURIComponent(sel.value),{credentials:'same-origin'});
        if(!response.ok)throw Error('HTTP '+response.status);
        const data=await response.json();
        summary.textContent=`${data.favorites} lượt lưu • ${data.views} lượt xem • ${data.searches} lượt tìm kiếm`;
        top.replaceChildren();for(const item of data.top||[]){const row=document.createElement('p');row.className='metric-row';const label=document.createElement('span');label.textContent=item.recipe__title;const number=document.createElement('strong');number.textContent=item.total;row.append(label,number);top.append(row);}
        if(!data.top?.length)top.textContent='Chưa có lượt lưu trong kỳ.';
        if(window.Chart){if(dashboardChart)dashboardChart.destroy();dashboardChart=new Chart(canvas,{type:'bar',data:{labels:data.daily.map(x=>x.date.slice(5)),datasets:[{label:'Lượt lưu',data:data.daily.map(x=>x.total),backgroundColor:'#45684b'}]},options:{scales:{y:{beginAtZero:true,ticks:{precision:0}}}}});}
      }catch(_){summary.textContent='Không tải được thống kê.';}
    }
    sel.addEventListener('change',refresh);refresh();
  }

  function initializeSpecialFilters(){
    const recipes=document.querySelector('#recipeFilterForm');
    if(recipes){
      restoreFilters();
      const result=document.querySelector('#recipeResults');
      const loader=document.querySelector('#recipeLoading');
      const update=(mode='push')=>{
        if(!recipes.reportValidity())return;
        const params=new URLSearchParams(new FormData(recipes));
        // Bỏ tham số trống để URL ngắn và dễ chia sẻ.
        for(const [key,value] of [...params])if(!String(value).trim())params.delete(key);
        const url=new URL(recipes.action||location.pathname,location.origin);
        url.search=params.toString();
        // Chỉ nhấn Áp dụng bộ lọc mới thay kết quả; nhập từ khóa không tự tìm.
        loadRegion(url.pathname+url.search,result,loader,mode);
      };
      recipes.addEventListener('submit',e=>{e.preventDefault();update();});
      document.querySelector('#clearRecipeFilters')?.addEventListener('click',()=>{
        recipes.reset();
        for(const el of recipes.elements)if(el.name && 'value' in el)el.value='';
        update();
      });
    }
    const trends=document.querySelector('#trendPeriodForm');
    if(trends){const sel=trends.querySelector('#period');const update=()=>{const url=new URL(trends.action||location.pathname,location.href);url.searchParams.set('period',sel.value);return loadRegion(url.toString(),document.querySelector('#trendResults'),document.querySelector('#trendLoading'));};
      sel.addEventListener('change',update);trends.addEventListener('submit',e=>{e.preventDefault();update();});}
  }
  // Tải trước trang khi người dùng rê chuột lên liên kết nội bộ, giúp chuyển mục nhanh hơn.
  document.addEventListener('pointerover',event=>{
    const link=event.target.closest('a[href]');
    if(!link || link.dataset.hkPrefetch || link.target || link.hasAttribute('download') || link.matches('[data-recipe-page]'))return;
    link.dataset.hkPrefetch='1';
    const url=new URL(link.href,location.href);
    if(!isAjaxAllowed(url) || url.href===location.href || prefetchCache.has(url.href))return;
    if(prefetchCache.size>12)prefetchCache.delete(prefetchCache.keys().next().value);
    fetch(url.href,{credentials:'same-origin',headers:{'X-Partial-Navigation':'1'}})
      .then(response=>response.ok?response.text():null)
      .then(html=>{if(html)prefetchCache.set(url.href,{html,time:Date.now()});})
      .catch(()=>{});
  },{passive:true});

  document.addEventListener('click',event=>{
    const link=event.target.closest('a[href]');if(!link||event.defaultPrevented||event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey||link.target||link.hasAttribute('download'))return;
    if(link.matches('[data-recipe-page]'))return;
    // Mở trang chi tiết công thức bằng điều hướng trình duyệt bình thường.
    // Không để partial-navigation/AJAX chặn click trên thẻ món ăn.
    if(link.closest('.recipe-card') || link.hasAttribute('data-no-partial'))return;
    const url=new URL(link.href,location.href);if(!isAjaxAllowed(url)||url.hash&&url.pathname===location.pathname&&url.search===location.search)return;
    
    event.preventDefault();loadMain(url.toString());
  });

  // Tra cứu công thức theo tên cho form thực đơn; chỉ tải tối đa 30 lựa chọn.
  let planSearchTimer;
  document.addEventListener('input',event=>{
    const input=event.target.closest('#planRecipeSearch');if(!input)return;
    clearTimeout(planSearchTimer);
    planSearchTimer=setTimeout(async()=>{
      const sel=document.querySelector('#planRecipeSelect');
      const status=document.querySelector('#planRecipeSearchStatus');
      if(!sel)return;
      if(status)status.textContent='Đang tìm món…';
      try{
        const url=new URL(input.dataset.source,location.origin);
        url.searchParams.set('q',input.value.trim());
        const res=await fetch(url,{credentials:'same-origin',headers:{'Accept':'application/json'}});
        if(!res.ok)throw new Error('HTTP '+res.status);
        const payload=await res.json();
        const oldVal=sel.value;
        sel.replaceChildren();
        for(const item of payload.results){const option=document.createElement('option');option.value=item.id;option.textContent=item.title;sel.appendChild(option);}
        if([...sel.options].some(x=>x.value===oldVal))sel.value=oldVal;
        if(status)status.textContent=payload.results.length?`Có ${payload.results.length} lựa chọn phù hợp (tối đa 30).`:'Không tìm thấy món phù hợp.';
      }catch(e){if(status)status.textContent='Không thể tra cứu món, vui lòng thử lại.';}
    },350);
  });
  // AJAX dành cho các vùng chức năng: server chỉ trả JSON + các mảnh HTML cần thay.
  document.addEventListener('submit', async event => {
    const form=event.target.closest('form[data-ajax-component]');
    if(!form || event.defaultPrevented)return;
    event.preventDefault();
    const button=event.submitter || form.querySelector('button[type=submit],button:not([type])');
    if(button)button.disabled=true;
    let status=document.getElementById('ajaxActionFeedback');
    if(!status){status=document.createElement('div');status.id='ajaxActionFeedback';status.className='container';status.setAttribute('role','status');document.querySelector('main')?.prepend(status);}
    status.textContent='Đang lưu…';
    try{
      const response=await fetch(form.action||location.href,{method:'POST',body:new FormData(form),credentials:'same-origin',headers:{'X-Requested-With':'PartialAction','Accept':'application/json'}});
      if(response.redirected){window.location.assign(response.url);return;}
      const payload=await response.json();
      if(!response.ok || !payload.ok){
        if(payload.errors){const detail=Object.values(payload.errors).flat().map(v=>v.message||String(v)).join(' ');throw Error(detail||payload.message);}
        throw Error(payload.message||'Không thể lưu dữ liệu');
      }
      for(const [selector, html] of Object.entries(payload.fragments||{})){
        const old=document.querySelector(selector);
        if(!old)continue;
        const doc=new DOMParser().parseFromString(html,'text/html');
        const replacement=doc.querySelector(selector);
        if(replacement)old.replaceWith(replacement);
      }
      if(typeof payload.favorite_count==='number'){
        const el=document.querySelector('#detailFavoriteCount');
        if(el)el.textContent=payload.favorite_count;
      }
      status.textContent=payload.message||'Đã lưu.';
    }catch(error){status.textContent='Không thể hoàn tất: '+error.message;}
    finally{if(button?.isConnected)button.disabled=false;}
  });
  // Phân trang chỉ cập nhật các thẻ món ăn, không tải lại thanh menu hoặc trang.
  document.addEventListener('click',event=>{
    const a=event.target.closest('#recipeResults a[data-recipe-page]');
    if(!a||event.defaultPrevented||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
    event.preventDefault();
    loadRegion(a.getAttribute('href'),document.querySelector('#recipeResults'),document.querySelector('#recipeLoading'));
  });
  // Chỉ thay vùng dữ liệu sau khi lưu/xóa; thanh điều hướng và các phần khác vẫn giữ nguyên.
  document.addEventListener('submit', async event => {
    const form=event.target.closest('form[data-ajax-refresh]');
    if(!form || event.defaultPrevented)return;
    const targetSelector=form.dataset.ajaxRefresh;
    const target=document.querySelector(targetSelector);
    if(!target)return;
    event.preventDefault();
    const button=event.submitter || form.querySelector('button[type="submit"],button:not([type])');
    if(button)button.disabled=true;
    target.setAttribute('aria-busy','true');
    let feedback=document.getElementById('ajaxActionFeedback');
    if(!feedback){feedback=document.createElement('div');feedback.id='ajaxActionFeedback';feedback.setAttribute('role','status');feedback.className='container';document.querySelector('main')?.prepend(feedback);}
    feedback.textContent='Đang lưu thay đổi…';
    try{
      const response=await fetch(form.action || location.href, {
        method:(form.method||'POST').toUpperCase(),
        body:new FormData(form), credentials:'same-origin',
        headers:{'X-Requested-With':'PartialAction'}
      });
      if(response.status===401 || response.status===403){throw Error('Bạn không có quyền thực hiện thao tác này.');}
      if(!response.ok)throw Error('Máy chủ trả về lỗi '+response.status);
      const finalURL=new URL(response.url);
      if(finalURL.origin!==location.origin){throw Error('Đường dẫn trả về không hợp lệ.');}
      if(finalURL.pathname.includes('/dang-nhap/') || finalURL.pathname.includes('/django-admin/')){
        window.location.assign(finalURL.href);return;
      }
      const html=await response.text();
      const parsed=new DOMParser().parseFromString(html,'text/html');
      const replacement=parsed.querySelector(targetSelector);
      if(!replacement)throw Error('Không nhận được nội dung cập nhật phù hợp.');
      target.replaceWith(replacement);
      if(targetSelector==='main'&&response.redirected&&finalURL.pathname!==location.pathname){history.pushState({ajax:true},'',finalURL.pathname+finalURL.search);}
      if(targetSelector==='main'){const nav=parsed.querySelector('#nav');if(nav){document.querySelector('#nav')?.replaceWith(nav);window.hkRefreshTheme?.();}const preference=parsed.querySelector('#hkThemePreference');if(preference){document.body.dataset.theme=preference.dataset.value||'light';try{localStorage.setItem('savora-theme',document.body.dataset.theme);}catch(_){}window.hkRefreshTheme?.();}document.dispatchEvent(new Event('hk:main-updated'));}
      if(targetSelector==='.console-main'){
        const oldSidebar=document.querySelector('.console-sidebar');
        const newSidebar=parsed.querySelector('.console-sidebar');
        if(oldSidebar&&newSidebar){const scroll=oldSidebar.querySelector('.console-menu')?.scrollTop||0;oldSidebar.replaceWith(newSidebar);const newScroll=newSidebar.querySelector('.console-menu');if(newScroll)newScroll.scrollTop=scroll;}
        if(response.redirected && finalURL.pathname!==location.pathname){history.replaceState({},'',finalURL.pathname+finalURL.search);}
      }
      // Với form có lỗi xác thực, lỗi sẽ hiện ngay trong biểu mẫu mới.
      const serverAlert=parsed.querySelector('.notices');
      if(serverAlert){feedback.replaceChildren(...Array.from(serverAlert.children).map(n=>n.cloneNode(true)));}
      else feedback.textContent='Đã cập nhật khu vực liên quan.';
      if(targetSelector==='#tong-quan')initializePageControls();window.hkUpdateCommerce?.();
    }catch(err){feedback.textContent='Không thể hoàn tất thao tác: '+err.message;}
    finally{if(button?.isConnected)button.disabled=false;const current=document.querySelector(targetSelector);current?.setAttribute('aria-busy','false');}
  });

  document.addEventListener('submit',event=>{
    const form=event.target;if(!form.matches('form')||form.hasAttribute('data-ajax-component')||event.defaultPrevented||form.id==='chatForm'||form.id==='recipeFilterForm'||form.id==='trendPeriodForm'||form.id==='hkSpinForm'||form.hasAttribute('data-no-partial'))return;
    const url=new URL(form.action||location.href,location.href);if(!isAjaxAllowed(url)||form.enctype==='multipart/form-data')return;
    const method=(form.method||'GET').toUpperCase();
    if(method==='GET'){event.preventDefault();url.search=new URLSearchParams(new FormData(form)).toString();loadMain(url.toString());return;}
    if(method!=='POST')return;
    event.preventDefault();const body=new FormData(form);const btn=event.submitter||form.querySelector('button[type=submit],button:not([type])');if(btn)btn.disabled=true;
    loadMain(url.toString(),{method:'POST',body}).finally(()=>{if(btn&&btn.isConnected)btn.disabled=false;});
  });
  window.addEventListener('popstate',()=>{
    if(document.querySelector('#recipeFilterForm')&&location.pathname.includes('/cong-thuc/')){
      restoreFilters();loadRegion(location.href,document.querySelector('#recipeResults'),document.querySelector('#recipeLoading'),'none');return;
    }
    if(document.querySelector('#trendPeriodForm')&&location.pathname.includes('/xu-huong/')){
      const select=document.querySelector('#period');select.value=new URLSearchParams(location.search).get('period')||'week';loadRegion(location.href,document.querySelector('#trendResults'),document.querySelector('#trendLoading'),'none');return;
    }
    loadMain(location.href,{historyMode:'none'});
  });

  document.addEventListener('submit',async event=>{
    const form=event.target.closest('#visionForm');if(!form)return;
    event.preventDefault();const result=document.getElementById('visionResult');
    const button=form.querySelector('[type=submit]');button.disabled=true;result.textContent='Đang phân tích ảnh…';
    try{const response=await fetch(form.action,{method:'POST',credentials:'same-origin',body:new FormData(form)});const data=await response.json();result.textContent=data.answer||data.error||'Không có kết quả.';}
    catch(_){result.textContent='Không thể kết nối dịch vụ nhận diện.';}
    finally{button.disabled=false;}
  });

  // Xem trước video được chọn từ máy tính trước khi lưu công thức.
  document.addEventListener('change',event=>{
    if(event.target.name!=='video_file')return;
    const preview=document.querySelector('#recipeVideoUploadPreview');
    const wrap=document.querySelector('#recipeVideoPreviewWrap');
    const label=document.querySelector('#recipeVideoPreviewLabel');
    if(!preview||!wrap)return;
    const file=event.target.files?.[0];
    if(preview.dataset.objectUrl){URL.revokeObjectURL(preview.dataset.objectUrl);delete preview.dataset.objectUrl;}
    if(!file){
      // Nếu đang sửa công thức và có video cũ, giữ nguyên phần xem trước hiện tại.
      if(!preview.querySelector('source')){preview.removeAttribute('src');wrap.hidden=true;}
      return;
    }
    const ext=(file.name.split('.').pop()||'').toLowerCase();
    if(!['mp4','webm','ogv'].includes(ext)||file.size>200*1024*1024){
      alert('Vui lòng chọn video MP4, WebM hoặc OGV, dung lượng tối đa 200 MB.');
      event.target.value='';
      if(!preview.querySelector('source'))wrap.hidden=true;
      return;
    }
    preview.querySelector('source')?.remove();
    preview.src=URL.createObjectURL(file);preview.dataset.objectUrl=preview.src;
    preview.load();wrap.hidden=false;
    if(label)label.textContent='Xem trước video đã chọn';
  });

  // Xem trước ảnh trên biểu mẫu quản lý công thức mà không tải lại trang.
  document.addEventListener('change',event=>{
    if(event.target.name!=='image_file')return;
    const preview=document.querySelector('#recipeUploadPreview');if(!preview)return;
    const file=event.target.files?.[0];
    if(preview.dataset.objectUrl){URL.revokeObjectURL(preview.dataset.objectUrl);delete preview.dataset.objectUrl;}
    if(!file){preview.removeAttribute('src');preview.style.display='none';return;}
    if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>5*1024*1024){
      alert('Vui lòng chọn ảnh JPG, PNG hoặc WebP tối đa 5 MB.');event.target.value='';preview.style.display='none';return;
    }
    preview.src=URL.createObjectURL(file);preview.dataset.objectUrl=preview.src;preview.style.display='block';
  });
  document.addEventListener('input',event=>{
    if(event.target.name!=='image')return;
    const preview=document.querySelector('#recipeUrlPreview');if(!preview)return;
    const raw=event.target.value.trim();
    try{const u=new URL(raw);if(u.protocol!=='https:')throw Error('URL không hợp lệ');preview.src=u.href;preview.style.display='block';}
    catch(_){preview.removeAttribute('src');preview.style.display='none';}
  });
    document.addEventListener('DOMContentLoaded',()=>{initializePageControls();initializeSpecialFilters();initQuickSuggestions();initDashboardMetrics();});
})();

// V11 commerce: mô hình minh họa (giữ nguyên chức năng tính toán cũ).
(function(){
  const currency=n=>new Intl.NumberFormat('vi-VN',{maximumFractionDigits:0}).format(Math.round(n))+' đ';
  const count=n=>new Intl.NumberFormat('vi-VN',{maximumFractionDigits:0}).format(Math.round(n));
  function updateSimulator(){
    const root=document.getElementById('hkSimulator');if(!root)return;
    const values={};for(const el of root.querySelectorAll('input[data-sim]'))values[el.dataset.sim]=Number(el.value);
    const members=Math.round(values.views*values.premiumRate/100);
    const clicks=Math.round(values.views*values.clickRate/100);
    const orders=Math.round(clicks*values.buyRate/100);
    const premium=members*values.premiumPrice;
    const affiliate=orders*values.commission;
    const revenue=premium+affiliate+values.ads;
    const profit=revenue-values.cost;
    const labels={views:count(values.views),premiumRate:values.premiumRate+'%',premiumPrice:currency(values.premiumPrice),clickRate:values.clickRate+'%',buyRate:values.buyRate+'%',commission:currency(values.commission),ads:currency(values.ads),cost:currency(values.cost)};
    const outputMap={views:'sim-views-output',premiumRate:'sim-premium-rate-output',premiumPrice:'sim-premium-price-output',clickRate:'sim-click-rate-output',buyRate:'sim-buy-rate-output',commission:'sim-commission-output',ads:'sim-ads-output',cost:'sim-cost-output'};
    for(const [key,id] of Object.entries(outputMap)){const el=document.getElementById(id);if(el)el.textContent=labels[key];}
    const valuesOut={'sim-members':count(members),'sim-orders':count(orders),'sim-revenue':currency(revenue),'sim-profit':currency(profit),'sim-premium':currency(premium),'sim-affiliate':currency(affiliate),'sim-ads-value':currency(values.ads)};
    for(const [id,value] of Object.entries(valuesOut)){const el=document.getElementById(id);if(el)el.textContent=value;}
    const base=Math.max(revenue,1);
    for(const [id,value] of Object.entries({'sim-bar-premium':premium,'sim-bar-affiliate':affiliate,'sim-bar-ads':values.ads})){
      const el=document.getElementById(id);if(el)el.style.width=(value/base*100).toFixed(2)+'%';
    }
  }
  window.hkUpdateCommerce=updateSimulator;
  document.addEventListener('DOMContentLoaded',updateSimulator);
  document.addEventListener('hk:main-updated',updateSimulator);
  document.addEventListener('input',event=>{if(event.target.matches('#hkSimulator input[data-sim]'))updateSimulator();});
  document.addEventListener('change',event=>{if(event.target.matches('select[data-auto-submit]'))event.target.form?.requestSubmit();});
})();

// HOAN KITCHEN V13.1 — vòng quay SVG có tên quà, quay đúng phần thưởng và tự đồng bộ.
(function () {
    const SVG_NS = 'http://www.w3.org/2000/svg';
    const COLORS = ['#f3d58f', '#14543d', '#f6e7b9', '#1c6047',
                    '#ebc979', '#174a37', '#f4dfaa', '#20583f'];
    let prizes = [];
    let spinning = false;
    let refreshTimer = null;
    let visibilityBound = false;

    const wheel = () => document.querySelector('.hk-wheel');
    const prizeList = () => document.getElementById('hkRemainingPrizes');
    const countNode = () => document.getElementById('hkPrizeCount');
    const resultNode = () => document.getElementById('wheelResult');
    const spinForm = () => document.getElementById('hkSpinForm');

    function normalizePrizes(items) {
        return (items || [])
            .map((item, index) => {
                if (typeof item === 'string') return { id: index + 1, name: item };
                return { id: item.id ?? index + 1, name: String(item.name || '').trim() };
            })
            .filter(item => item.name);
    }

    function readInitialPrizes() {
        const list = prizeList();
        if (!list) return [];
        return normalizePrizes(Array.from(list.querySelectorAll('[data-prize-id], span'))
            .map((node, index) => ({
                id: node.dataset.prizeId || index + 1,
                name: node.textContent.trim()
            })));
    }

    function wrapName(name, maxChars, maxLines = 3) {
        const words = String(name).trim().split(/\s+/).filter(Boolean);
        const lines = [];
        let line = '';

        words.forEach(word => {
            if (!line) {
                line = word;
            } else if ((line + ' ' + word).length <= maxChars) {
                line += ' ' + word;
            } else {
                lines.push(line);
                line = word;
            }
        });
        if (line) lines.push(line);

        if (lines.length > maxLines) {
            const kept = lines.slice(0, maxLines - 1);
            kept.push(lines.slice(maxLines - 1).join(' '));
            return kept;
        }
        return lines;
    }

    function svgElement(tag, attrs = {}) {
        const el = document.createElementNS(SVG_NS, tag);
        Object.entries(attrs).forEach(([key, value]) => el.setAttribute(key, String(value)));
        return el;
    }

    function sectorPath(cx, cy, radius, startDeg, endDeg) {
        const toPoint = angle => {
            const rad = angle * Math.PI / 180;
            return {
                x: cx + radius * Math.cos(rad),
                y: cy + radius * Math.sin(rad)
            };
        };
        const start = toPoint(startDeg);
        const end = toPoint(endDeg);
        const largeArc = endDeg - startDeg > 180 ? 1 : 0;
        return `M ${cx} ${cy} L ${start.x} ${start.y} A ${radius} ${radius} 0 ${largeArc} 1 ${end.x} ${end.y} Z`;
    }

    function renderWheel(items) {
        const host = wheel();
        if (!host) return;

        const clean = normalizePrizes(items);
        prizes = clean;
        host.dataset.prizeCount = String(clean.length);

        const svg = svgElement('svg', {
            class: 'hk-wheel-graphic',
            viewBox: '0 0 800 800',
            role: 'img',
            'aria-label': clean.length
                ? `Vòng quay gồm ${clean.length} phần thưởng`
                : 'Vòng quay hiện chưa có phần thưởng'
        });

        const cx = 400;
        const cy = 400;
        const radius = 382;

        if (clean.length) {
            const step = 360 / clean.length;
            clean.forEach((prize, index) => {
                const start = -90 + index * step;
                const end = start + step;
                const mid = (start + end) / 2;
                const rad = mid * Math.PI / 180;
                const labelRadius = clean.length <= 4 ? 238 : clean.length <= 8 ? 245 : 255;
                const x = cx + labelRadius * Math.cos(rad);
                const y = cy + labelRadius * Math.sin(rad);
                const fill = COLORS[index % COLORS.length];
                const textColor = index % 2 === 0 ? '#173c2e' : '#fff9e9';

                svg.appendChild(svgElement('path', {
                    d: sectorPath(cx, cy, radius, start, end),
                    fill,
                    class: 'hk-wheel-sector'
                }));

                const fontSize = clean.length <= 4 ? 31
                    : clean.length <= 6 ? 27
                    : clean.length <= 8 ? 23
                    : clean.length <= 12 ? 19 : 15;
                const maxChars = clean.length <= 4 ? 19
                    : clean.length <= 6 ? 16
                    : clean.length <= 8 ? 13
                    : clean.length <= 12 ? 10 : 8;
                const lines = wrapName(prize.name, maxChars, 3);

                const label = svgElement('text', {
                    x, y,
                    fill: textColor,
                    'font-size': fontSize,
                    class: 'hk-wheel-prize-label',
                    'aria-label': prize.name
                });

                const lineHeight = fontSize * 1.18;
                const firstDy = -((lines.length - 1) * lineHeight) / 2;
                lines.forEach((line, lineIndex) => {
                    label.appendChild(svgElement('tspan', {
                        x,
                        dy: lineIndex === 0 ? firstDy : lineHeight
                    }));
                    label.lastChild.textContent = line;
                });
                svg.appendChild(label);
            });
        } else {
            svg.appendChild(svgElement('circle', {
                cx, cy, r: radius, fill: '#174331', class: 'hk-wheel-sector'
            }));
        }

        // Tâm và viền được vẽ sau các múi để luôn nổi rõ.
        svg.appendChild(svgElement('circle', {
            cx, cy, r: 91, class: 'hk-wheel-center-disc'
        }));
        if (clean.length) {
            const centerTop = svgElement('text', {
                x: cx, y: 385, class: 'hk-wheel-center-text', 'font-size': 29
            });
            centerTop.textContent = 'HOAN';
            svg.appendChild(centerTop);
            const centerBottom = svgElement('text', {
                x: cx, y: 425, class: 'hk-wheel-center-text', 'font-size': 24
            });
            centerBottom.textContent = 'KITCHEN';
            svg.appendChild(centerBottom);
        } else {
            const emptyTop = svgElement('text', {
                x: cx, y: 385, class: 'hk-wheel-center-text', 'font-size': 20
            });
            emptyTop.textContent = 'CHƯA CÓ';
            svg.appendChild(emptyTop);
            const emptyBottom = svgElement('text', {
                x: cx, y: 415, class: 'hk-wheel-center-text', 'font-size': 16
            });
            emptyBottom.textContent = 'PHẦN THƯỞNG';
            svg.appendChild(emptyBottom);
        }
        svg.appendChild(svgElement('circle', {
            cx, cy, r: 390, class: 'hk-wheel-rim'
        }));

        host.replaceChildren(svg);
    }

    function renderPrizeList(items) {
        const list = prizeList();
        const count = countNode();
        const clean = normalizePrizes(items);

        if (list) {
            list.replaceChildren();
            if (clean.length) {
                clean.forEach(prize => {
                    const chip = document.createElement('span');
                    chip.dataset.prizeId = String(prize.id);
                    chip.textContent = prize.name;
                    list.appendChild(chip);
                });
            } else {
                const empty = document.createElement('p');
                empty.textContent = 'Đã hết phần thưởng trong vòng quay.';
                list.appendChild(empty);
            }
        }

        if (count) count.textContent = `(${clean.length})`;

        const button = spinForm()?.querySelector('button');
        if (button && !button.textContent.includes('Đã quay hôm nay')) {
            button.disabled = clean.length === 0;
        }
        renderWheel(clean);
    }

    function showWin(data) {
        const result = resultNode();
        if (!result) return;
        result.replaceChildren();

        const title = document.createElement('strong');
        title.className = 'hk-wheel-win';
        title.textContent = `🎉 Chúc mừng! Bạn đã trúng: ${data.prize}`;
        result.appendChild(title);

        if (data.description) {
            const detail = document.createElement('p');
            detail.textContent = `Điều kiện sử dụng: ${data.description}`;
            result.appendChild(detail);
        }

        const link = document.createElement('a');
        link.className = 'hk-wheel-inbox';
        link.href = data.notification_url || '/hop-thu/thong-bao/';
        link.textContent = 'Mở thông báo nhận thưởng →';
        result.appendChild(link);
    }

    async function animateToPrize(prizeId, prizeName, before) {
        const host = wheel();
        const graphic = host?.querySelector('.hk-wheel-graphic');
        if (!graphic || !before.length) return;

        const index = Math.max(0, before.findIndex(item => String(item.id) === String(prizeId)) >= 0
            ? before.findIndex(item => String(item.id) === String(prizeId))
            : before.findIndex(item => item.name === prizeName));
        const step = 360 / before.length;
        const middleAngle = -90 + (index + 0.5) * step;
        const finalOffset = ((-90 - middleAngle) % 360 + 360) % 360;
        const totalRotation = 360 * 6 + finalOffset;

        try {
            const animation = graphic.animate(
                [{ transform: 'rotate(0deg)' }, { transform: `rotate(${totalRotation}deg)` }],
                { duration: 4800, easing: 'cubic-bezier(.12,.76,.12,1)', fill: 'forwards' }
            );
            await animation.finished;
        } catch (_) {
            // Trình duyệt không hỗ trợ Web Animations: vẫn hiển thị kết quả từ máy chủ.
        }
    }

    async function fetchLatestPrizes() {
        const host = wheel();
        const source = host?.dataset.prizeSource;
        if (!source || spinning || document.visibilityState === 'hidden') return;

        try {
            const response = await fetch(source, {
                credentials: 'same-origin',
                cache: 'no-store',
                headers: { 'Accept': 'application/json' }
            });
            if (!response.ok) return;
            const data = await response.json();
            if (!data.ok) return;

            const latest = normalizePrizes(data.prizes);
            const changed = latest.length !== prizes.length ||
                latest.some((item, index) =>
                    String(item.id) !== String(prizes[index]?.id) ||
                    item.name !== prizes[index]?.name
                );

            if (changed) renderPrizeList(latest);
        } catch (_) {
            // Giữ nguyên vòng quay hiện tại nếu tạm thời mất kết nối.
        }
    }

    async function handleSpin(event) {
        const form = event.target.closest('#hkSpinForm');
        if (!form || spinning) return;

        event.preventDefault();
        const button = form.querySelector('button');
        const result = resultNode();
        if (!button || !result) return;

        const before = prizes.length ? [...prizes] : readInitialPrizes();
        if (!before.length) {
            result.textContent = 'Hiện chưa có phần thưởng để quay.';
            return;
        }

        spinning = true;
        button.disabled = true;
        button.textContent = 'Đang quay…';
        result.textContent = 'Vòng quay đang chạy, chúc bạn may mắn!';

        try {
            const response = await fetch(form.action, {
                method: 'POST',
                body: new FormData(form),
                credentials: 'same-origin',
                headers: {
                    'X-Requested-With': 'XMLHttpRequest',
                    'Accept': 'application/json'
                }
            });
            const data = await response.json();

            if (!response.ok || !data.ok) {
                throw new Error(data.message || 'Không thể quay lúc này.');
            }

            await animateToPrize(data.prize_id, data.prize, before);
            showWin(data);
            button.textContent = 'Đã quay hôm nay';
            button.disabled = true;
            renderPrizeList(data.remaining_prizes || []);
        } catch (error) {
            result.textContent = error.message || 'Không thể kết nối vòng quay. Vui lòng thử lại.';
            button.textContent = 'Quay ngay';
            button.disabled = false;
        } finally {
            spinning = false;
        }
    }

    function initializeWheel() {
        const host = wheel();
        if (!host) {
            if (refreshTimer) {
                clearInterval(refreshTimer);
                refreshTimer = null;
            }
            return;
        }

        const initial = readInitialPrizes();
        renderPrizeList(initial);

        const form = spinForm();
        if (form && !form.dataset.wheelBound) {
            form.addEventListener('submit', handleSpin);
            form.dataset.wheelBound = '1';
        }

        fetchLatestPrizes();
        if (refreshTimer) clearInterval(refreshTimer);
        refreshTimer = setInterval(fetchLatestPrizes, 5000);

        if (!visibilityBound) {
            document.addEventListener('visibilitychange', () => {
                if (document.visibilityState === 'visible') fetchLatestPrizes();
            });
            visibilityBound = true;
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initializeWheel, { once: true });
    } else {
        initializeWheel();
    }

    document.addEventListener('hk:main-updated', initializeWheel);
    window.hkPaintWheel = fetchLatestPrizes;
})();


// V12: kiểm tra trạng thái Premium mà không reload toàn trang.
(function(){
let timer=null;
function init(){
 if(timer){clearInterval(timer);timer=null;}
 const box=document.getElementById('hkPaymentStatus');if(!box||!box.dataset.source)return;
 const poll=async()=>{
  if(!box.isConnected){if(timer)clearInterval(timer);timer=null;return;}
  try{const r=await fetch(box.dataset.source,{credentials:'same-origin',headers:{'Accept':'application/json'}});
   if(!r.ok)return;const data=await r.json();
   if(data.verified){box.replaceChildren();const p=document.createElement('p');p.textContent=data.status==='demo'?'Premium thử nghiệm đã được kích hoạt.':'✓ Thanh toán đã được xác minh. Premium đang hoạt động.';box.append(p);
    const a=document.createElement('a');a.href='/cua-hang/premium/';a.textContent='Đến Premium →';box.append(a);clearInterval(timer);timer=null;}
   else if(data.status==='expired'){box.textContent='Yêu cầu đã hết hạn. Vui lòng tạo yêu cầu mới.';clearInterval(timer);timer=null;}
  }catch(_){}
 };timer=setInterval(poll,10000);
}
 document.addEventListener('DOMContentLoaded',init);
 // main thay đổi bằng AJAX; dùng event nội bộ được phát ở hàm loadMain.
 document.addEventListener('hk:main-updated',init);
})();

// Hộp thư: lấy tin nhắn mới và số thông báo qua JSON, không tải lại trang.
(function(){
 let chatPoll=null,notificationPoll=null;
 function bind(){
  if(chatPoll){clearInterval(chatPoll);chatPoll=null;}
  if(notificationPoll){clearInterval(notificationPoll);notificationPoll=null;}
  const box=document.getElementById('hkThreadMessages');
  if(box?.dataset.updates){
   const refresh=async()=>{
    if(!box.isConnected){clearInterval(chatPoll);chatPoll=null;return;}
    const url=new URL(box.dataset.updates,location.href);url.searchParams.set('after',box.dataset.lastId||'0');
    try{const response=await fetch(url,{credentials:'same-origin',headers:{'Accept':'application/json'}});
     if(!response.ok)return;const data=await response.json();
     for(const msg of data.messages||[]){
      const row=document.createElement('div');row.className='hk-chat-line'+(msg.mine?' mine':'');
      const sender=document.createElement('strong');sender.textContent=msg.sender;
      const text=document.createElement('p');text.textContent=msg.text;const date=document.createElement('small');date.textContent=msg.time;
      row.append(sender,text,date);box.append(row);box.dataset.lastId=String(msg.id);
     }
     if(data.messages?.length)box.scrollTop=box.scrollHeight;
    }catch(_){}
   };chatPoll=setInterval(refresh,7000);
  }
  const badge=document.getElementById('hkUnreadCount');
  const messageBadge=document.getElementById('hkUnreadMessages');
  const countSource=badge?.dataset.source||messageBadge?.dataset.source;
  if(countSource){notificationPoll=setInterval(async()=>{
   if(!badge?.isConnected&&!messageBadge?.isConnected){clearInterval(notificationPoll);notificationPoll=null;return;}
   try{const r=await fetch(countSource,{credentials:'same-origin',headers:{'Accept':'application/json'}});
    if(!r.ok)return;
    const result=await r.json();
    if(badge)badge.textContent=result.unread?`(${result.unread})`:'';
    if(messageBadge)messageBadge.textContent=result.unread_messages?`(${result.unread_messages})`:'';
   }catch(_){}
  },18000);}
 }
 document.addEventListener('DOMContentLoaded',bind);
 document.addEventListener('hk:main-updated',bind);
})();


// V13: theo dõi thanh toán đơn hàng; chỉ báo thành công khi webhook đã xác minh.
(function(){
  let orderPaymentTimer=null;
  function initOrderPayment(){
    if(orderPaymentTimer){clearInterval(orderPaymentTimer);orderPaymentTimer=null;}
    const box=document.getElementById('hkOrderPaymentStatus');
    if(!box||!box.dataset.source)return;
    const poll=async()=>{
      if(!box.isConnected){clearInterval(orderPaymentTimer);orderPaymentTimer=null;return;}
      try{
        const response=await fetch(box.dataset.source,{credentials:'same-origin',headers:{'Accept':'application/json'}});
        if(!response.ok)return;
        const data=await response.json();
        if(data.verified){
          box.replaceChildren();
          const title=document.createElement('strong');title.textContent='✓ Thanh toán đã được xác minh.';
          const note=document.createElement('p');note.textContent='Cửa hàng sẽ sớm xử lý đơn hàng của bạn.';
          box.append(title,note);clearInterval(orderPaymentTimer);orderPaymentTimer=null;
        }else if(data.status==='expired'){
          box.textContent='Yêu cầu thanh toán đã hết hạn. Vui lòng liên hệ cửa hàng.';
          clearInterval(orderPaymentTimer);orderPaymentTimer=null;
        }
      }catch(_){}
    };
    orderPaymentTimer=setInterval(poll,10000);
  }
  document.addEventListener('DOMContentLoaded',initOrderPayment);
  document.addEventListener('hk:main-updated',initOrderPayment);
})();
