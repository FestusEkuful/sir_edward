/* Sir Edward's: the connection to the ordering database (Supabase), shared by the menu,
   tracking and staff pages. Sets window.sirDb to a Supabase client, or to null with
   window.sirDbState saying why: 'unconfigured' (config.js is empty) or 'unavailable'
   (the Supabase library didn't load, for example offline). */
(function () {
  var cfg = window.SIR_EDWARDS_CONFIG || {};
  window.sirDb = null;
  if (!cfg.supabaseUrl || !cfg.supabaseKey) { window.sirDbState = 'unconfigured'; return; }
  if (!window.supabase || !window.supabase.createClient) { window.sirDbState = 'unavailable'; return; }
  window.sirDb = window.supabase.createClient(cfg.supabaseUrl, cfg.supabaseKey);
  window.sirDbState = 'ready';
})();
