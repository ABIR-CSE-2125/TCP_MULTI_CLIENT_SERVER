
#ifndef TEST_ALLOCATOR_HPP
#define TEST_ALLOCATOR_HPP

#include <atomic>
#include <cstddef>
#include <memory>
#include <new>
#include <iostream>
class AllocationFailure
{
public:
    static inline std::atomic<bool> fail_next_allocation{false};
};

template <typename T>
class TestAllocator
{
public:
    using value_type = T;

    TestAllocator() noexcept = default;

    template <typename U>
    TestAllocator(const TestAllocator<U> &) noexcept
    {
    }

    T *allocate(std::size_t n)
    {
        // if (AllocationFailure::fail_next_allocation.exchange(false))
        // {
        //     throw std::bad_alloc();
        // }
        std::cout << "[TEST_ALLOCATOR] allocate() called\n";

        if (AllocationFailure::fail_next_allocation.exchange(false))
        {
            std::cout << "[TEST_ALLOCATOR] Throwing bad_alloc\n";
            throw std::bad_alloc();
        }

        return std::allocator<T>{}.allocate(n);
    }

    void deallocate(T *ptr, std::size_t n) noexcept
    {
        std::allocator<T>{}.deallocate(ptr, n);
    }
};

template <typename T, typename U>
bool operator==(const TestAllocator<T> &, const TestAllocator<U> &) noexcept
{
    return true;
}

template <typename T, typename U>
bool operator!=(const TestAllocator<T> &, const TestAllocator<U> &) noexcept
{
    return false;
}

#endif
