try {
  document.documentElement.dataset.mode = localStorage.getItem('paper') === 'dark' ? 'dark' : 'light'
} catch { document.documentElement.dataset.mode = 'light' }
