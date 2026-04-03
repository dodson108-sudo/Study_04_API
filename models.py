from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    google_id = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True)
    nickname = Column(String)
    avatar_url = Column(String)
    preferences = Column(Text, default='{}')
    created_at = Column(DateTime, default=datetime.utcnow)

    saved_recipes = relationship("SavedRecipe", back_populates="user")
    ingredient_history = relationship("IngredientHistory", back_populates="user")


class SavedRecipe(Base):
    __tablename__ = "saved_recipes"
    id = Column(String, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    saved_at = Column(DateTime, default=datetime.utcnow)
    source_ingredients = Column(Text, default='[]')
    options = Column(Text, default='{}')
    recipe = Column(Text, default='{}')
    memo = Column(Text, default='')
    is_favorite = Column(Boolean, default=False)

    user = relationship("User", back_populates="saved_recipes")


class IngredientHistory(Base):
    __tablename__ = "ingredient_history"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    analyzed_at = Column(DateTime, default=datetime.utcnow)
    ingredients = Column(Text, default='[]')

    user = relationship("User", back_populates="ingredient_history")
