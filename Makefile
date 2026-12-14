
.DEFAULT_GOAL := all

CXX = g++
CXXFLAGS = -std=c++17 -Wall -Wextra -Wpedantic -pthread -Iinclude -I.

# Executables
PRODUCTION_TARGET = build/tcp_server.exe
VALIDATION_TARGET = build/tcp_validation.exe

# Shared production components
COMMON_SOURCES = \
	src/communication.cpp \
	src/config.cpp \
	src/thread_pool.cpp \
	src/unique_socket.cpp \
	src/active_client_guard.cpp \
	src/logger.cpp \
	src/client_connection.cpp\
	src/production_client_queue.cpp

VALIDATION_SCENARIO_SOURCES = validation/scenario/test_scenario.cpp validation/composition/validation_dependencies.cpp validation/operation/simulated_accept.cpp validation/operation/worker_fault.cpp validation/queue/validation_client_queue.cpp

COMMON_OBJECTS = $(patsubst %.cpp,build/%.o,$(COMMON_SOURCES))
VALIDATION_SCENARIO_OBJECTS = $(patsubst %.cpp,build/%.o,$(VALIDATION_SCENARIO_SOURCES))

# Separate entry points
PRODUCTION_OBJECT = build/src/server.o
VALIDATION_OBJECT = build/validation/server.o

ALL_OBJECTS = $(COMMON_OBJECTS) $(PRODUCTION_OBJECT) $(VALIDATION_OBJECT) $(VALIDATION_SCENARIO_OBJECTS)
DEPS = $(ALL_OBJECTS:.o=.d)

.PHONY: all production validation clean

all: $(PRODUCTION_TARGET) $(VALIDATION_TARGET) 

production: $(PRODUCTION_TARGET)

validation: $(VALIDATION_TARGET) 

# Production executable
$(PRODUCTION_TARGET): $(PRODUCTION_OBJECT) $(COMMON_OBJECTS)
	$(CXX) $^ -o $@

# Validation executable
$(VALIDATION_TARGET): $(VALIDATION_OBJECT) $(COMMON_OBJECTS) $(VALIDATION_SCENARIO_OBJECTS)
	$(CXX) $^ -o $@

# Compile source files into separate object paths
build/%.o: %.cpp
	mkdir -p $(dir $@)
	$(CXX) $(CXXFLAGS) -MMD -MP -c $< -o $@

-include $(DEPS)

clean:
	rm -rf build
