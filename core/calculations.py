"""Adult estimates only; not a clinical assessment."""
def bmr(weight, height, age, sex):
    if min(weight,height,age)<=0: raise ValueError("Positive parameters required")
    return 10*weight + 6.25*height - 5*age + (5 if sex=="male" else -161)

def tdee(weight,height,age,sex,activity_factor):
    return bmr(weight,height,age,sex)*activity_factor

def net_exercise_kcal(met, weight, minutes):
    if weight<=0 or minutes<=0 or met<1: raise ValueError("Invalid exercise parameters")
    return (met-1)*3.5*weight*minutes/200

def goal_adjustment(goal):
    return {"維持體重":0,"溫和減脂":-300,"溫和增重":250}[goal]
