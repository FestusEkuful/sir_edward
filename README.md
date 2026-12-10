# Sir Edward's Restaurant website

A Django site. The menu (dishes, drinks, prices, photos) is edited in the admin panel at `/admin/`, and the homepage and menu page are built from it. Online ordering, order tracking and the staff page still use a Supabase database from the browser; they move to Django in the next phases (see "Moving to Django" below).

## Running it on your computer

You need [uv](https://docs.astral.sh/uv/). It installs Python's packages for this project (Django and Pillow, listed in `pyproject.toml` and pinned in `uv.lock`) into `.venv/` the first time you run a command.

```sh
uv run python manage.py migrate          # create or update the database (db.sqlite3)
uv run python manage.py load_menu        # first time only: add the starting dishes and drinks
uv run python manage.py createsuperuser  # your own admin account
uv run python manage.py runserver        # then open http://127.0.0.1:8000
```

The admin is at http://127.0.0.1:8000/admin/. Run the tests with `uv run python manage.py test`.

`load_menu` is safe to run again: it only adds items that are missing and never changes ones already there.

## Changing the menu (the admin panel)

Sign in at `/admin/` and open **Menu items**.

- **Prices and switches:** change the price, **Available**, **On the homepage** or **On the menu** straight in the list, then press **Save** at the bottom.
- **Sold out tonight:** untick **Available**, or tick several items and choose **Mark selected items as sold out** from **Action**. They stay on the menu with "Sold out today" and can't be ordered.
- **Add a dish or drink:** **Add menu item**. Choose its category, upload a photo (food only) and move the **Focus** and **Zoom** sliders until the preview shows the food well on the menu's plate and the homepage card. Big photos are scaled down to 1600 px automatically.
- **Chef's Specials** on the homepage are the dishes ticked **On the homepage** (up to six).
- **Categories:** food categories (Starters, Mains…) set the order dishes appear in; drinks categories become the groups under "Drinks". Untick **Can be ordered online** for things served in the restaurant only (like Wine & beer): they show their price but have no + button.
- **Order:** lower **Position** numbers come first, for categories and for items within a category.

### Until orders move to Django

The prices customers are **charged** are still worked out by Supabase, from its `menu_items` table. So for now:

- A **price change** in the admin must also be made in Supabase (**Table Editor → menu_items**), or the order total won't match the menu.
- A **new item** must also be added to Supabase's `menu_items`, with its **slug** (shown in the admin) as the `id`, or ordering it fails.
- The delivery fee is `delivery_fee` in Supabase's `shop_settings`; `DELIVERY_FEE` in `assets/js/order.js` only sets what the order panel shows.

## Folder structure

```
sir_edward's_restaurant/
├── manage.py               Django's command-line tool
├── pyproject.toml, uv.lock The Python packages the site needs
├── siredwards/             The project: settings.py (configuration), urls.py (the site's addresses)
├── menu/                   The menu app
│   ├── models.py           Category and MenuItem: what the admin edits
│   ├── admin.py            How the admin panel shows them
│   ├── views.py            The homepage and the menu page
│   ├── tests.py            Tests for all of the above
│   ├── migrations/         Database changes, made with `makemigrations`
│   ├── management/commands/load_menu.py   The starting menu
│   └── static/menu/        The admin's photo preview
├── templates/              The pages
│   ├── base.html           Shared by the public pages: head, header, footer
│   ├── partials/           icons.html, info.html (contact bar), order_control.html (the + button)
│   ├── home.html, menu.html, track.html, credits.html
│   └── staff.html          The staff page (its own layout; not linked from the site)
├── assets/                 CSS, JavaScript and images, served at /assets/
│   ├── css/                base.css (every page), home.css, menu.css, track.css, staff.css
│   ├── js/                 main.js (every page), order.js, track.js, staff.js, config.js and db.js (Supabase)
│   └── images/             favicon.svg, photos/ (the stand-in photos and credits.json)
├── media/                  Photos uploaded in the admin (not in git)
└── supabase/setup.sql      The ordering database, until orders move to Django
```

Pages and addresses: `/` homepage, `/menu/`, `/track/`, `/staff/`, `/credits/`, `/admin/`.

## Online ordering (Supabase, for now)

Customers order on the menu page and follow their order on `/track/`. **Track Order** in the menu bar opens their latest order on the phone or computer they ordered from; anywhere else, they enter the order number and the phone number they ordered with (both must match; orders from the last 7 days). Staff see new orders on `/staff/` as they arrive, with a chime that repeats until someone confirms the order, and move each order through its stages:

New → Confirmed → Preparing → Ready → Out for delivery (delivery only) → Delivered or Collected. Any order can be cancelled; cancelled and finished orders can be restored or reopened from "Finished today".

Supabase works out every price and total itself, so a customer can't change what they pay. Customers can only place orders and see their own. Only staff can see or change orders, and every stage change is logged with the staff member's name.

### Setting it up

1. **Run the database setup.** In Supabase, open **SQL Editor → New query**, paste the whole of `supabase/setup.sql`, and press **Run**. It's safe to run again.
2. **Connect the site.** The project URL and publishable key are in `assets/js/config.js`. Never put the secret key, the service_role key or the database password there: everyone who visits the site can read it.
3. **Stop strangers creating accounts.** In **Authentication → Sign In / Providers**, turn off **Allow new users to sign up**.

Location sharing ("Use my current location") and the staff page's screen-stays-on both need the site on `https://`.

### Staff accounts (Supabase)

- **Add someone:** in Supabase, **Authentication → Users → Add user → Create new user** with their email and a password, ticking **Auto Confirm User**. Then in the SQL Editor run:

  ```sql
  insert into public.staff (user_id, name) select id, 'Ama' from auth.users where email = 'ama@example.com';
  ```
- **Remove someone:** `update public.staff set active = false where name = 'Ama';`
- **Using the staff page:** open `/staff/` on the kitchen tablet or PC, sign in, and tap **Start taking orders** (browsers only allow sound after a tap). Keep the page open.

## Moving to Django

1. **Menu and admin panel.** Done.
2. **Orders:** placing, tracking and finding orders move into Django; prices are then charged from the admin's menu, and the Supabase steps above go away.
3. **Staff and roles:** front of house, kitchen, driver and manager accounts in Django, each allowed only their own order changes; the staff page moves over.
4. **Going live:** hosting, a Postgres database, and storage for uploaded photos.

## Before going live

These are placeholders to replace with real details:

- **Prices and dishes:** in the admin (and in Supabase until phase 2).
- **Contact details:** the address, opening hours and phone numbers in `templates/partials/info.html`, and the phone number in `templates/track.html`.
- **The "10+ Years of Experience" badge** in `templates/home.html`.
- **Social links:** the Facebook, Instagram and Pinterest icons in `templates/base.html` link to `#`.
- **Photos:** free stand-ins from Wikimedia Commons. Some licences (CC BY, CC BY-SA) require credit, so either link to `/credits/` from the site or replace them with your own photos in the admin.
- **Gallery:** the Gallery link points to the About section until a gallery exists.
- **Settings:** set `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS` on the server (see the top of `siredwards/settings.py`), and `TIME_ZONE` to the restaurant's.
