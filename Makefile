.DEFAULT_GOAL := all

CXX = g++
CXXFLAGS = -std=c++17 -Wall -Wextra -Wpedantic -pthread -Iinclude

TARGET = build/tcp_server.exe
CONFIG = config/server.conf

SOURCES = src/server.cpp src/communication.cpp src/config.cpp src/thread_pool.cpp src/unique_socket.cpp src/active_client_guard.cpp src/logger.cpp src/client_connection.cpp

OBJECTS = $(patsubst src/%.cpp,build/%.o,$(SOURCES))
DEPS = $(OBJECTS:.o=.d)

.PHONY: all clean

all: $(TARGET)

$(TARGET): $(OBJECTS) $(CONFIG)
	$(CXX) $(OBJECTS) -o $@

build/%.o: src/%.cpp
	mkdir -p build
	$(CXX) $(CXXFLAGS) -MMD -MP -c $< -o $@

-include $(DEPS)

clean:
	rm -f $(OBJECTS) $(DEPS) $(TARGET)