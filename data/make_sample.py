import random, pandas as pd
random.seed(7)
names = ["Aarav Shah","Priya Nair","Rohan Mehta","Sneha Iyer","Karan Patil","Divya Rao","Vikram Singh","Neha Joshi","Amit Kulkarni","Pooja Desai"]
rows = []
for i in range(1, 61):
    n = random.choice(names); g = random.choice(["Male","male","M","Female","female","F"])
    age = random.randint(21, 58); em = n.split()[0].lower() + str(i) + "@example.com"
    ph = "9" + "".join(random.choices("0123456789", k=9))
    d = random.choice(["2023-%02d-%02d","%02d/%02d/2023","%02d-%02d-2022"]) 
    dt = d % (random.randint(1,12), random.randint(1,28)) if d.startswith("2023-") else d % (random.randint(13,28), random.randint(1,12))
    rows.append([i, n, g, age, em, ph, dt, random.randint(30,90)*1000, random.choice(["Pune","Mumbai","Delhi"])])
df = pd.DataFrame(rows, columns=["id","name","gender","age","email","phone","join_date","salary","city"]).astype(str)
df.loc[3,"name"] = "  Rohan  Mehta "; df.loc[5,"age"] = ""; df.loc[9,"age"] = "-4"; df.loc[12,"age"] = "abc"
df.loc[7,"email"] = "priya.nair#example"; df.loc[8,"email"] = "KARAN@Example.COM"; df.loc[14,"email"] = ""
df.loc[10,"phone"] = "+91 98765-43210"; df.loc[11,"phone"] = "12345"; df.loc[20,"phone"] = "098765 43211"
df.loc[15,"join_date"] = "15 Mar 2023"; df.loc[16,"join_date"] = "not a date"
df.loc[18,"salary"] = "₹45,000"; df.loc[19,"salary"] = "9500000"; df.loc[22,"salary"] = ""
df.loc[25,"city"] = "pune "; df.loc[26,"city"] = "MUMBAI"
df = pd.concat([df, df.iloc[[2,30]]], ignore_index=True)
df.to_csv("data/sample_messy.csv", index=False)
