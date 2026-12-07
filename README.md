# STETS — Spor Tesisi ve Ekipman Takip Sistemi

**Sports Facility and Equipment Tracking System**

STETS is a web application for managing a single sports complex. It handles fields and facilities, sports equipment, stock and maintenance in one place, so these no longer need to be tracked on paper or in scattered spreadsheets. The user interface is in Turkish.

> **Status:** Project preparation. No application code yet. The technology stack has not been finalized.

---

## Features

- **Authentication and roles:** e-mail/password login, account lock after repeated failed attempts, role-based access control, user management, password change and reset.
- **Equipment and inventory:** product categories, counted and serial-numbered equipment, stock entries, withdrawals and corrections, full movement history, search and filters.
- **Minimum stock alerts:** automatic "Düşük Stok" (low stock) alerts that resolve themselves when stock is replenished.
- **Assignment and return (Zimmet):** equipment assigned to staff and athletes with a quantity and due date, partial and full returns, condition tracking (Sağlam / Hasarlı / Kayıp), and overdue tracking.
- **Facilities and fields:** facility records, status (open, under maintenance, faulty, closed) with change history, and availability.
- **Turf maintenance:** periodic maintenance plans, automatic next-date calculation, maintenance records, and upcoming/overdue maintenance alerts.
- **Fault and repair tracking:** fault reports for equipment and facilities, a repair workflow, scrapping with administrator approval, and a list of unusable equipment.
- **Dashboard and reports:** summary indicators, stock / movement / maintenance / usage reports, and PDF and Excel export.
- **Audit log:** a record of critical actions.

Out of scope: accounting, payroll and online payments.

## User roles

| Role | Responsibilities |
|---|---|
| **Yönetici** (Administrator) | User management, facility definition, scrap approval, all reports and the dashboard |
| **Depo Sorumlusu** (Warehouse Manager) | Products and stock, stock movements, equipment assignment and returns |
| **Teknik Personel** (Technical Staff) | Maintenance plans and records, facility status, fault inspection and repair |

Staff and athletes who receive equipment are recorded as persons in the system but do not log in.

## Team

| Member | GitHub | Module |
|---|---|---|
| Kusai (repository owner) | [@SoDiablo](https://github.com/SoDiablo) | Core system, authentication, dashboard, reporting and integration |
| Lina | [@Linassar](https://github.com/Linassar) | Equipment and inventory management |
| Hussam | [@HUSSAM-ALSHARIF](https://github.com/HUSSAM-ALSHARIF) | Assignment and return management |
| Hilana | [@hilananassar](https://github.com/hilananassar) | Facilities, maintenance and fault management |

## Technology

To be decided. This section will list the frontend, backend, database and tooling once the stack is approved.

## Getting started

Setup and run instructions will be added when the application skeleton is created.

<!--
Planned sections:
- Prerequisites
- Installation
- Environment variables (copy .env.example to .env)
- Running the app
- Running tests
-->

## Contributing (team members)

- Each member works only on their own feature branch:

  | Member | Branch |
  |---|---|
  | Kusai | `feature/sodiablo-core` |
  | Lina | `feature/linassar-inventory` |
  | Hussam | `feature/hussam-alsharif-assignments` |
  | Hilana | `feature/hilananassar-facilities` |

- Open a Pull Request to `main`. The repository owner reviews and merges.
- No direct pushes to `main` and no force pushes.
- Never commit `.env` files, credentials or local planning folders. `.gitignore` already excludes them.

## License

University course project. All rights reserved by the team members unless stated otherwise.
