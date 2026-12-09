(function(){
  var t=localStorage.getItem('nx-theme');if(t)document.documentElement.setAttribute('data-bs-theme',t);
  document.addEventListener('DOMContentLoaded',function(){
    var b=document.getElementById('themeBtn');
    if(b)b.addEventListener('click',function(){var n=document.documentElement.getAttribute('data-bs-theme')==='dark'?'light':'dark';
      document.documentElement.setAttribute('data-bs-theme',n);localStorage.setItem('nx-theme',n);});
    var m=document.getElementById('menuBtn');if(m)m.addEventListener('click',function(){document.getElementById('sidebar').classList.toggle('open')});
    document.querySelectorAll('.toast-auto').forEach(function(e){setTimeout(function(){e.classList.remove('show');setTimeout(function(){e.remove()},300)},5000)});
    document.querySelectorAll('form[data-confirm]').forEach(function(f){f.addEventListener('submit',function(e){if(!confirm(f.dataset.confirm))e.preventDefault()})});
    var a=document.querySelector('.sb-sub.show');if(a)a.scrollIntoView&&a.previousElementSibling.scrollIntoView({block:'nearest'});
  });
})();
