/* Browser sources use the same Qt translations as the Windows application. */
class OverlayLocale {
  constructor() {
    this.text = {};
    this.ranks = {};
    this.number = new Intl.NumberFormat('en');
    this.percent = new Intl.NumberFormat('en', { style: 'percent' });
  }

  apply(data) {
    this.text = data.text;
    this.ranks = data.ranks;
    this.number = new Intl.NumberFormat(data.locale);
    this.percent = new Intl.NumberFormat(data.locale, { style: 'percent' });
    document.documentElement.lang = data.language;
    document.querySelectorAll('[data-i18n]').forEach(element => {
      element.textContent = this.get(element.dataset.i18n, element.textContent);
    });
  }

  get(key, fallback) {
    return this.text[key] ?? fallback;
  }

  rank(value) {
    const [, tier, division] = /^(.*) (I{1,3})$/.exec(value) || [];
    return tier ? `${this.ranks[tier] ?? tier} ${division}` : this.ranks[value] ?? value;
  }

  listen(events, refresh) {
    events.addEventListener('locale', event => {
      this.apply(JSON.parse(event.data));
      refresh();
    });
  }
}
