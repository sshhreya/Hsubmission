"""DEMO DATA ONLY. Run: python -m app.seed   (adds clearly fake customers/orders for local development)."""
import random
from datetime import timedelta
from decimal import Decimal

from sqlmodel import Session, select

from app.database.session import engine
from app.models import Customer, Order, OrderItem, OrderStatusHistory, utcnow

FIRST = ["Aarav", "Diya", "Rohan", "Meera", "Kabir", "Isha", "Vihaan", "Ananya", "Arjun", "Sneha", "Rahul", "Priya"]
LAST = ["Sharma", "Patil", "Desai", "Iyer", "Kulkarni", "Joshi", "Nair", "Mehta"]
PRODUCTS = [("Alphonso Mango Box", 1499), ("Kokum Syrup", 349), ("Cashew Pack 1kg", 899), ("Handloom Saree", 4200),
            ("Coastal Spice Kit", 650), ("Copper Bottle", 799)]


def main():
    random.seed(7)
    with Session(engine) as s:
        if s.exec(select(Customer)).first():
            print("Data already present; skipping."); return
        oid = 5000
        for i in range(40):
            c = Customer(external_id=1000 + i, email=f"demo{i}@example.com", first_name=random.choice(FIRST),
                         last_name=random.choice(LAST), phone=f"+91 98{random.randint(10000000, 99999999)}")
            s.add(c); s.flush()
            for _ in range(random.choice([0, 1, 1, 2, 3, 5, 6])):
                oid += 1
                at = utcnow() - timedelta(days=random.randint(1, 200))
                items = [(n, pr, random.randint(1, 3)) for n, pr in random.sample(PRODUCTS, random.randint(1, 3))]
                status = random.choice(["completed"] * 6 + ["processing", "cancelled"])
                o = Order(external_id=oid, customer_id=c.id, status=status, payment_status="Razorpay", ordered_at=at,
                          total=sum(Decimal(p) * q for _, p, q in items))
                s.add(o); s.flush()
                for n, p, q in items:
                    s.add(OrderItem(order_id=o.id, product_name=n, quantity=q, unit_price=Decimal(p)))
                s.add(OrderStatusHistory(order_id=o.id, status="processing", changed_at=at))
                if status != "processing":
                    s.add(OrderStatusHistory(order_id=o.id, status=status, changed_at=at + timedelta(days=2)))
        s.commit()
        print("Seeded demo data.")


if __name__ == "__main__":
    main()
