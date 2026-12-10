# Sir Edward's Restaurant website

A Django site. The menu (dishes, drinks, prices, photos) is edited in the admin panel at `/admin/`, and the homepage and menu page are built from it. Customers order online and follow their order; staff sign in to a live order board at `/staff/`, where each role can make only its own moves.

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

The prices customers are charged come from here: change a price and the next order uses it. Orders already placed keep the prices they were placed at.

**Delivery fee:** **Orders → Shop settings**.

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
├── orders/                 The orders app
│   ├── models.py           Order, OrderItem, OrderEvent (each change of stage), ShopSettings (delivery fee)
│   ├── services.py         The rules for placing, finding and moving orders
│   ├── views.py, urls.py   The tracking page and the JSON API
│   ├── admin.py            Orders and shop settings in the admin
│   └── tests.py
├── staff/                  The staff app
│   ├── roles.py            The roles and which order moves each may make
│   ├── views.py, urls.py   The board, signing in and out, and the board's JSON API
│   ├── admin.py            Staff accounts in the admin (what managers may change)
│   └── tests.py
├── templates/              The pages
│   ├── base.html           Shared by the public pages: head, header, footer
│   ├── partials/           icons.html, info.html (contact bar), order_control.html (the + button)
│   ├── home.html, menu.html, track.html, credits.html
│   ├── staff.html          The order board (its own layout; not linked from the site)
│   └── staff/login.html    Staff sign-in
├── assets/                 CSS, JavaScript and images, served at /assets/
│   ├── css/                base.css (every page), home.css, menu.css, track.css, staff.css
│   ├── js/                 main.js (every page), order.js, track.js, staff.js (the board)
│   └── images/             favicon.svg, photos/ (the stand-in photos and credits.json)
└── media/                  Photos uploaded in the admin (not in git)
```

Pages and addresses: `/` homepage, `/menu/`, `/track/`, `/staff/` (sign in at `/staff/login/`), `/credits/`, `/admin/`.

## Online ordering

Customers order on the menu page and follow their order on `/track/`. **Track Order** in the menu bar opens their latest order on the phone or computer they ordered from; anywhere else, they enter the order number and the phone number they ordered with (both must match; orders from the last 7 days). The number alone isn't enough, because order numbers run in sequence and anyone could guess one. The tracking page checks for changes every 15 seconds.

Orders go through these stages: New → Confirmed → Preparing → Ready → Out for delivery (delivery only) → Delivered or Collected, or Cancelled.

How it works:

- `orders/services.py` holds the rules. Prices and the delivery fee come from the database, never from the browser, so a customer can't change what they pay. Sold-out items and things served in the restaurant only can't be ordered. A delivery needs an address, or a shared location accurate to 100 m. One phone number can place 3 orders in 10 minutes.
- `orders/views.py` is the JSON API the page scripts call: `POST /api/orders/` places an order, `GET /api/orders/<token>/` shows one to its customer (without the phone number or exact location), `POST /api/orders/find/` finds one by number and phone. POSTs need Django's CSRF token, which the menu and tracking pages set.
- Order numbers start at 1001.

## Staff and roles

Everyone who handles orders has their own account, so the board and each order's history show who did what.

**Adding someone:** in the admin, **Authentication and authorization → Users → Add user**. Choose a username and password, press **Save**, then add their name and tick their role or roles under **Groups**, and save again. They sign in at `/staff/login/`. To stop someone signing in, untick **Active** (their name stays on the orders they handled).

| Role | On the board they can… | Admin panel |
|---|---|---|
| **Front of house** | confirm new orders, cancel them before cooking starts, hand over collection orders (Collected) | no |
| **Kitchen** | start cooking a confirmed order, mark it ready | no |
| **Driver** | take a ready delivery out, mark it delivered | no |
| **Manager** | make any move, including cancelling or restoring any order | yes: the menu, orders, the delivery fee and staff accounts |

Each role can also take back its own last move ("Back a step"), so a mis-tap can be put right. Someone can have several roles (a small team might give one person Front of house and Driver). Your own account, made with `createsuperuser`, can do everything; managers can't see it or make themselves superusers.

**The board** (`/staff/`): press **Start taking orders** (this lets the tablet chime and keeps its screen on). It checks for orders every 5 seconds and chimes while any are waiting in New. Tap a card for the whole order, the customer's phone, a map link and the history. A card only shows the buttons the signed-in person may press, and the server checks again: if someone else has just moved the order on, the tap is refused rather than undoing their change. **Finished today** lists completed and cancelled orders.

How it works: roles are Django groups, created by `migrate` (`staff/apps.py` runs `ensure_roles` in `staff/roles.py` after each migrate). `MOVES` in `staff/roles.py` says which moves each role makes; `allowed_moves` works out what a person may do with an order right now, for the buttons and for the check in `POST /staff/api/orders/<id>/status/`.

Orders are also in the admin under **Orders**, to search past orders and see their history.

## Moving to Django

1. **Menu and admin panel.** Done.
2. **Orders:** placing, tracking and finding orders, and the delivery fee. Done.
3. **Staff and roles:** staff accounts and roles, and the order board in Django. Supabase is gone. Done.
4. **Going live:** hosting, a Postgres database, storage for uploaded photos, and a limit on wrong passwords at sign-in (for example django-axes).

## Before going live

These are placeholders to replace with real details:

- **Prices, dishes and the delivery fee ($3.50 for now):** in the admin.
- **Contact details:** the address, opening hours and phone numbers in `templates/partials/info.html`, and the phone number in `templates/track.html`.
- **The "10+ Years of Experience" badge** in `templates/home.html`.
- **Social links:** the Facebook, Instagram and Pinterest icons in `templates/base.html` link to `#`.
- **Photos:** free stand-ins from Wikimedia Commons. Some licences (CC BY, CC BY-SA) require credit, so either link to `/credits/` from the site or replace them with your own photos in the admin.
- **Gallery:** the Gallery link points to the About section until a gallery exists.
- **Settings:** set `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS` on the server (see the top of `siredwards/settings.py`), and `TIME_ZONE` to the restaurant's.
